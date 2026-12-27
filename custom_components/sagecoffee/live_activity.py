"""Optional, per-machine Companion app warm-up updates."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from hashlib import sha256
from time import monotonic
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

_LOGGER = logging.getLogger(__name__)


class Activities:
    """Own delivery and timers for one account, outside the state listener."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, options: Mapping[str, Any]
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.targets = (
            {
                name
                for name in options.get("phones", [])
                if name.startswith("mobile_app_")
            }
            if options.get("live_activity")
            else set()
        )
        self.delay = int(options.get("ready_minutes", 2)) * 60
        self.active: dict[str, tuple[int | None, float]] = {}
        self.dismiss: dict[str, Callable[[], None]] = {}
        self._tasks: set[asyncio.Task] = set()
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}

    @callback
    def update(self, serial: str, phase: str | None, progress: int | None) -> None:
        if not self.targets:
            return
        if phase == "warming":
            if cancel := self.dismiss.pop(serial, None):
                cancel()
            now = monotonic()
            previous = self.active.get(serial)
            if previous and (progress == previous[0] or now - previous[1] < 15):
                return
            self.active[serial] = (progress, now)
            self._send(serial, "Heating up", progress)
        elif phase == "ready" and serial in self.active:
            del self.active[serial]
            if not self.delay:
                self._send(serial, "clear_notification")
                return
            self._send(serial, "Ready to brew", 100)

            @callback
            def finish(_now):
                self.clear(serial)

            self.dismiss[serial] = async_call_later(self.hass, self.delay, finish)
        elif phase == "asleep":
            self.clear(serial)

    @callback
    def clear(self, serial: str) -> None:
        cancel = self.dismiss.pop(serial, None)
        if cancel:
            cancel()
        if self.active.pop(serial, None) is not None or cancel:
            self._send(serial, "clear_notification")

    def _send(self, serial: str, message: str, progress: int | None = None) -> None:
        tag = sha256(f"{self.entry_id}/{serial}".encode()).hexdigest()[:20]
        data: dict[str, Any] = {"tag": f"sagecoffee_{tag}", "live_update": True}
        payload = {"message": message, "data": data}
        if message != "clear_notification":
            payload["title"] = "Sage Coffee"
            data.update(alert_once=True, notification_icon="mdi:coffee")
            if progress is not None:
                data.update(
                    progress=progress,
                    progress_max=100,
                    progress_bar_direction="increasing",
                )
                data["critical_text"] = "Ready" if progress == 100 else f"{progress}%"
        for target in self.targets:
            task = self.hass.async_create_task(self._deliver(target, tag, payload))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _deliver(self, target: str, tag: str, payload: dict[str, Any]) -> None:
        # Keep clear messages behind earlier updates, even with a slow phone.
        async with self._locks.setdefault((target, tag), asyncio.Lock()):
            try:
                async with asyncio.timeout(5):
                    await self.hass.services.async_call(
                        "notify", target, payload, blocking=True
                    )
            except Exception as err:  # noqa: BLE001 - isolate third-party notification failures
                _LOGGER.warning(
                    "Warm-up notification unavailable (%s)", type(err).__name__
                )

    async def stop(self) -> None:
        for serial in self.active.keys() | self.dismiss.keys():
            self.clear(serial)
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
