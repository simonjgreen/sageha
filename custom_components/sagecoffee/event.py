"""New water fault reports for Sage Coffee appliances."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SageCoffeeConfigEntry, SageCoffeeCoordinator
from .entity import SageCoffeeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SageCoffeeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one water fault event entity per appliance."""
    coordinator = entry.runtime_data
    async_add_entities(
        SageCoffeeWaterFaultEvent(coordinator, appliance)
        for appliance in coordinator.appliances
    )


class SageCoffeeWaterFaultEvent(SageCoffeeEntity, EventEntity):
    """Fire only when a known clear report is followed by a water fault."""

    # Keep the last event stable so reconnection cannot replay a notification.
    _requires_live_report = False
    _attr_translation_key = "water_fault"
    _attr_event_types = ["water_fault"]
    _attr_icon = "mdi:water-alert"

    def __init__(self, coordinator: SageCoffeeCoordinator, appliance: Any) -> None:
        """Use cached state as a baseline without replaying an existing fault."""
        super().__init__(coordinator, appliance)
        self._attr_unique_id = f"{self._serial}_water_fault"
        state = coordinator.get_state(self._serial) or {}
        self._previous_fault = state.get("water_fault")

    @callback
    def _handle_coordinator_update(self) -> None:
        """Ignore inconclusive reports and repeats until an explicit clear."""
        state = self.coordinator.get_state(self._serial) or {}
        fault = state.get("water_fault")
        if self.available and fault is not None:
            if fault and self._previous_fault is False:
                self._trigger_event("water_fault", {"error_codes": state["error_codes"]})
            self._previous_fault = fault
        super()._handle_coordinator_update()
