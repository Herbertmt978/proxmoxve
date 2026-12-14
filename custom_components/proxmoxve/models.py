"""Models for Proxmox VE integration."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.helpers.typing import Undefined


@dataclasses.dataclass
class ProxmoxNodeData:
    """Data parsed from the Proxmox API for Node."""

    type: str
    cpu: float
    disk_total: float
    disk_used: float
    model: str
    memory_total: float | Undefined
    memory_used: float | Undefined
    memory_free: float | Undefined
    status: str | Undefined
    swap_total: float | Undefined
    swap_free: float | Undefined
    swap_used: float | Undefined
    uptime: int | Undefined
    version: str
    qemu_on: int
    qemu_on_list: list
    lxc_on: int
    lxc_on_list: list


@dataclasses.dataclass
class ProxmoxVMData:
    """Data parsed from the Proxmox API for QEMU."""

    type: str
    name: str
    node: str
    cpu: float | Undefined
    disk_total: float | Undefined
    disk_used: float | Undefined
    health: str | Undefined
    memory_total: float | Undefined
    memory_used: float | Undefined
    memory_free: float | Undefined
    network_in: float | Undefined
    network_out: float | Undefined
    status: str | Undefined
    uptime: int | Undefined


@dataclasses.dataclass
class ProxmoxLXCData:
    """Data parsed from the Proxmox API for LXC."""

    type: str
    name: str
    node: str
    cpu: float | Undefined
    disk_total: float | Undefined
    disk_used: float | Undefined
    memory_total: float | Undefined
    memory_used: float | Undefined
    memory_free: float | Undefined
    network_in: float | Undefined
    network_out: float | Undefined
    status: str | Undefined
    swap_total: float | Undefined
    swap_free: float | Undefined
    swap_used: float | Undefined
    uptime: int | Undefined


@dataclasses.dataclass
class ProxmoxStorageData:
    """Data parsed from the Proxmox API for Storage."""

    type: str
    node: str
    name: str
    content: str | Undefined
    disk_used: float | Undefined
    disk_total: float | Undefined


@dataclasses.dataclass
class ProxmoxZFSData:
    """Data parsed from the Proxmox API for ZFS."""

    type: str
    node: str
    name: str
    health: str | Undefined
    size: float | Undefined
    alloc: float | Undefined
    free: float | Undefined


@dataclasses.dataclass
class ProxmoxUpdateData:
    """Data parsed from the Proxmox API for Updates."""

    type: str
    node: str
    updates_list: list | Undefined
    total: float | Undefined
    update: bool | Undefined


@dataclasses.dataclass
class ProxmoxDiskData:
    """Data parsed from the Proxmox API for Disks."""

    type: str
    node: str
    disk_id: str | None
    path: str
    serial: str | None
    model: str | None
    vendor: str | None
    disk_type: str | None
    size: float | Undefined
    health: str | Undefined
    disk_rpm: float | Undefined
    temperature: float | Undefined
    temperature_air: float | Undefined
    power_cycles: int | Undefined
    power_hours: int | Undefined
    life_left: int | Undefined
    power_loss: int | Undefined
    disk_wearout: float | Undefined


@dataclasses.dataclass
class ProxmoxTaskData:
    """Data parsed from the Proxmox API for Tasks."""

    type: str
    node: str
    failed_count: int
    recent_failures: list[dict[str, str | int]] | Undefined
    last_failure_time: int | Undefined
