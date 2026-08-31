"""Shared pacing for recurring Proxmox API reads."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from time import monotonic
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


class ProxmoxPollingGate:
    """Bound concurrency and spread recurring coordinator API reads."""

    def __init__(self, max_concurrent: int, min_spacing: float) -> None:
        """Initialize a disabled polling gate."""
        if max_concurrent < 1:
            msg = "max_concurrent must be at least 1"
            raise ValueError(msg)
        if min_spacing < 0:
            msg = "min_spacing cannot be negative"
            raise ValueError(msg)

        self._enabled = False
        self._min_spacing = min_spacing
        self._next_start = 0.0
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._start_lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        """Return whether recurring request pacing is active."""
        return self._enabled

    def enable(self) -> None:
        """Enable pacing after initial config-entry setup."""
        self._enabled = True

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        """Yield when a recurring coordinator request may start."""
        if not self._enabled:
            yield
            return

        async with self._semaphore:
            async with self._start_lock:
                delay = self._next_start - monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                self._next_start = monotonic() + self._min_spacing
            yield
