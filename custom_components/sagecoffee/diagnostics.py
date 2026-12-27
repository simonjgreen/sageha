"""Allowlisted appliance diagnostics without names, serials or raw reports."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant

from sagecoffee.errors import fault_label

from . import SageCoffeeConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SageCoffeeConfigEntry
) -> dict[str, Any]:
    """Include only the fields needed to interpret connectivity and faults."""
    coordinator = entry.runtime_data
    machines = []
    for appliance in coordinator.appliances:
        state = coordinator.get_state(appliance.serial_number) or {}
        firmware = state.get("firmware")
        versions = {}
        if isinstance(firmware, dict):
            for key in ("appVersion", "sompro_image", "mcu0", "otaServiceVersion"):
                value = firmware.get(key)
                if isinstance(value, str) and re.fullmatch(
                    r"v?\d{1,5}(?:\.\d{1,5}){1,4}", value
                ):
                    versions[key] = value
        model = appliance.model or ""
        status = state.get("reported_state")
        wake = state.get("remote_wake")
        machines.append(
            {
                "model": model if re.fullmatch("[BS]ES[0-9]{3,4}", model) else None,
                "firmware": versions,
                "state": status
                if status in ("warming", "asleep", "ready", "offline")
                else None,
                "remote_wake": wake if isinstance(wake, bool) else None,
                "water_fault": state.get("water_fault")
                if isinstance(state.get("water_fault"), bool)
                else None,
                "faults": [
                    {"code": code, "label": fault_label(code)}
                    for code in state.get("error_codes", [])
                    if type(code) is int
                ],
            }
        )
    return {"cloud_connected": coordinator.cloud_connected, "appliances": machines}
