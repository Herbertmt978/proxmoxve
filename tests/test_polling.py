"""Tests for Proxmox polling intervals and pacing."""

from __future__ import annotations

import asyncio
from contextlib import ExitStack
from datetime import timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.proxmoxve import DOMAIN, async_setup_entry
from custom_components.proxmoxve.const import (
    CONF_DISKS_ENABLE,
    CONF_LXC,
    CONF_NODES,
    CONF_QEMU,
    CONF_REALM,
    CONF_STORAGE,
    CONF_TASKS_ENABLE,
    CONF_TOKEN_NAME,
    COORDINATORS,
    HARDWARE_UPDATE_INTERVAL,
    STATUS_UPDATE_INTERVAL,
    TASK_UPDATE_INTERVAL,
    UPDATE_CHECK_INTERVAL,
    ProxmoxType,
)
from custom_components.proxmoxve.coordinator import (
    ProxmoxDiskCoordinator,
    ProxmoxLXCCoordinator,
    ProxmoxNodeCoordinator,
    ProxmoxQEMUCoordinator,
    ProxmoxStorageCoordinator,
    ProxmoxTaskCoordinator,
    ProxmoxUpdateCoordinator,
    ProxmoxZFSCoordinator,
)
from custom_components.proxmoxve.polling import ProxmoxPollingGate

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_disabled_gate_does_not_delay() -> None:
    """Initial setup reads should not be paced."""
    gate = ProxmoxPollingGate(max_concurrent=2, min_spacing=1.0)

    with patch(
        "custom_components.proxmoxve.polling.asyncio.sleep", new_callable=AsyncMock
    ) as mock_sleep:
        async with gate.slot():
            pass

    assert not gate.enabled
    mock_sleep.assert_not_awaited()


async def test_enabled_gate_spaces_request_starts() -> None:
    """Recurring request starts should respect the configured spacing."""
    now = 0.0

    async def advance_clock(delay: float) -> None:
        nonlocal now
        now += delay

    gate = ProxmoxPollingGate(max_concurrent=2, min_spacing=1.0)
    gate.enable()

    with (
        patch(
            "custom_components.proxmoxve.polling.monotonic",
            side_effect=lambda: now,
        ),
        patch(
            "custom_components.proxmoxve.polling.asyncio.sleep",
            new=AsyncMock(side_effect=advance_clock),
        ) as mock_sleep,
    ):
        async with gate.slot():
            pass
        async with gate.slot():
            pass

    mock_sleep.assert_awaited_once_with(1.0)


async def test_enabled_gate_limits_concurrency_while_spacing() -> None:
    """Spacing should still permit two slow jobs, but never a third."""
    now = 0.0

    async def advance_clock(delay: float) -> None:
        nonlocal now
        now += delay

    gate = ProxmoxPollingGate(max_concurrent=2, min_spacing=1.0)
    gate.enable()
    two_workers_entered = asyncio.Event()
    release_workers = asyncio.Event()
    active_workers = 0
    max_active_workers = 0

    async def worker() -> None:
        nonlocal active_workers, max_active_workers
        async with gate.slot():
            active_workers += 1
            max_active_workers = max(max_active_workers, active_workers)
            if active_workers == 2:
                two_workers_entered.set()
            await release_workers.wait()
            active_workers -= 1

    with (
        patch(
            "custom_components.proxmoxve.polling.monotonic",
            side_effect=lambda: now,
        ),
        patch(
            "custom_components.proxmoxve.polling.asyncio.sleep",
            new=AsyncMock(side_effect=advance_clock),
        ) as mock_sleep,
    ):
        tasks = [asyncio.create_task(worker()) for _ in range(3)]
        try:
            await asyncio.wait_for(two_workers_entered.wait(), timeout=1)
            assert active_workers == 2
        finally:
            release_workers.set()
            await asyncio.gather(*tasks)

    assert max_active_workers == 2
    assert mock_sleep.await_count == 2


@pytest.mark.parametrize(
    ("max_concurrent", "min_spacing", "message"),
    [
        (0, 1.0, "max_concurrent must be at least 1"),
        (2, -0.1, "min_spacing cannot be negative"),
    ],
)
def test_gate_rejects_invalid_settings(
    max_concurrent: int, min_spacing: float, message: str
) -> None:
    """Invalid polling settings should fail immediately."""
    with pytest.raises(ValueError, match=message):
        ProxmoxPollingGate(
            max_concurrent=max_concurrent,
            min_spacing=min_spacing,
        )


@pytest.mark.parametrize(
    ("coordinator_class", "kwargs", "expected_seconds"),
    [
        (
            ProxmoxNodeCoordinator,
            {"api_category": ProxmoxType.Node, "node_name": "pve"},
            STATUS_UPDATE_INTERVAL,
        ),
        (
            ProxmoxQEMUCoordinator,
            {"api_category": ProxmoxType.QEMU, "qemu_id": 101},
            STATUS_UPDATE_INTERVAL,
        ),
        (
            ProxmoxLXCCoordinator,
            {"api_category": ProxmoxType.LXC, "container_id": 100},
            STATUS_UPDATE_INTERVAL,
        ),
        (
            ProxmoxStorageCoordinator,
            {
                "api_category": ProxmoxType.Storage,
                "storage_id": "storage/pve/local",
            },
            HARDWARE_UPDATE_INTERVAL,
        ),
        (
            ProxmoxZFSCoordinator,
            {
                "api_category": ProxmoxType.ZFS,
                "node_name": "pve",
                "zfs_id": "rpool",
            },
            HARDWARE_UPDATE_INTERVAL,
        ),
        (
            ProxmoxDiskCoordinator,
            {
                "api_category": ProxmoxType.Disk,
                "node_name": "pve",
                "disk_id": "disk-1",
            },
            HARDWARE_UPDATE_INTERVAL,
        ),
        (
            ProxmoxUpdateCoordinator,
            {"api_category": ProxmoxType.Update, "node_name": "pve"},
            UPDATE_CHECK_INTERVAL,
        ),
        (
            ProxmoxTaskCoordinator,
            {"api_category": ProxmoxType.Tasks, "node_name": "pve"},
            TASK_UPDATE_INTERVAL,
        ),
    ],
)
async def test_coordinator_intervals(
    hass: HomeAssistant,
    coordinator_class,
    kwargs: dict,
    expected_seconds: int,
) -> None:
    """Each resource class should use its intended refresh interval."""
    config_entry = MockConfigEntry(domain=DOMAIN, data={})
    token = config_entries.current_entry.set(config_entry)
    try:
        coordinator = coordinator_class(
            hass=hass,
            proxmox=MagicMock(),
            polling_gate=ProxmoxPollingGate(2, 1.0),
            **kwargs,
        )
    finally:
        config_entries.current_entry.reset(token)

    assert coordinator.update_interval == timedelta(seconds=expected_seconds)


async def test_setup_shares_and_enables_one_gate(hass: HomeAssistant) -> None:
    """All coordinators for one config entry should share an enabled gate."""

    class FakeCoordinator:
        def __init__(
            self, *, polling_gate: ProxmoxPollingGate, **kwargs: object
        ) -> None:
            self.polling_gate = polling_gate
            self.data = SimpleNamespace(
                model="Test CPU",
                version="8.4",
                name="Test resource",
                node="pve",
            )

        async def async_refresh(self) -> None:
            return None

    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Polling test",
        version=7,
        minor_version=1,
        data={
            CONF_HOST: "192.0.2.1",
            CONF_PORT: 8006,
            CONF_USERNAME: "test-user",
            CONF_PASSWORD: "test-password",
            CONF_TOKEN_NAME: "",
            CONF_REALM: "pam",
            CONF_VERIFY_SSL: True,
            CONF_NODES: ["pve"],
            CONF_QEMU: ["101"],
            CONF_LXC: ["100"],
            CONF_STORAGE: ["storage/pve/local"],
        },
        options={
            CONF_DISKS_ENABLE: False,
            CONF_TASKS_ENABLE: True,
        },
    )
    config_entry.add_to_hass(hass)

    def initial_api_data(_proxmox: object, api_path: str) -> list[dict[str, Any]]:
        if api_path == "nodes":
            return [{"node": "pve"}]
        return [
            {"id": "node/pve", "node": "pve"},
            {"id": "qemu/101", "node": "pve", "vmid": 101},
            {"id": "lxc/100", "node": "pve", "vmid": 100},
            {"id": "storage/pve/local", "node": "pve"},
        ]

    coordinator_patches = [
        patch(f"custom_components.proxmoxve.{name}", FakeCoordinator)
        for name in (
            "ProxmoxNodeCoordinator",
            "ProxmoxQEMUCoordinator",
            "ProxmoxLXCCoordinator",
            "ProxmoxStorageCoordinator",
            "ProxmoxTaskCoordinator",
            "ProxmoxUpdateCoordinator",
            "ProxmoxDiskCoordinator",
            "ProxmoxZFSCoordinator",
        )
    ]

    with ExitStack() as stack:
        for coordinator_patch in coordinator_patches:
            stack.enter_context(coordinator_patch)
        stack.enter_context(
            patch(
                "custom_components.proxmoxve.ProxmoxClient.build_client",
                return_value=None,
            )
        )
        stack.enter_context(
            patch(
                "custom_components.proxmoxve.ProxmoxClient.get_api_client",
                return_value=MagicMock(),
            )
        )
        stack.enter_context(
            patch(
                "custom_components.proxmoxve.get_api",
                side_effect=initial_api_data,
            )
        )
        stack.enter_context(patch("custom_components.proxmoxve.device_info"))
        stack.enter_context(
            patch.object(
                hass.config_entries,
                "async_forward_entry_setups",
                new=AsyncMock(),
            )
        )
        assert await async_setup_entry(hass, config_entry)

    coordinators = config_entry.runtime_data[COORDINATORS]
    gates = {id(coordinator.polling_gate) for coordinator in coordinators.values()}

    assert len(gates) == 1
    assert next(iter(coordinators.values())).polling_gate.enabled
