"""Select platform for Sage Coffee integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SageCoffeeConfigEntry, SageCoffeeCoordinator
from .const import DOMAIN, STATE_ASLEEP
from .entity import SageCoffeeEntity

_LOGGER = logging.getLogger(__name__)

# Available themes based on Sage Coffee API
AVAILABLE_THEMES = ["dark", "light"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SageCoffeeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sage Coffee select entities."""
    coordinator = entry.runtime_data

    entities: list[SelectEntity] = [
        SageCoffeeThemeSelect(coordinator, appliance)
        for appliance in coordinator.appliances
    ]

    entities.extend(
        MachineSetting(coordinator, appliance, key)
        for appliance in coordinator.appliances
        if appliance.model in ("BES995", "SES995")
        for key in ("auto_off_after", "screen_temperature_unit")
    )
    async_add_entities(entities)


class SageCoffeeThemeSelect(SageCoffeeEntity, SelectEntity):
    """Represents the color theme select."""

    _attr_translation_key = "color_theme"
    _attr_icon = "mdi:palette"
    _attr_options = AVAILABLE_THEMES

    def __init__(
        self,
        coordinator: SageCoffeeCoordinator,
        appliance: Any,
    ) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator, appliance)
        self._attr_unique_id = f"{self._serial}_color_theme"

    @property
    def current_option(self) -> str | None:
        """Return the current theme."""
        state = self.coordinator.get_state(self._serial)
        if state is None:
            return None
        theme = state.get("theme")
        if theme and theme in self._attr_options:
            return theme
        return None

    @property
    def available(self) -> bool:
        """Return if the entity is available."""
        state = self.coordinator.get_state(self._serial)
        if not super().available or state is None:
            return False
        reported_state = state.get("reported_state")
        return bool(reported_state) and reported_state.lower() != STATE_ASLEEP

    async def async_select_option(self, option: str) -> None:
        """Set the color theme."""
        if option not in self._attr_options:
            raise ValueError(f"Invalid theme: {option}")

        try:
            await self.coordinator.client.set_color_theme(option, self._serial)
            # Update the state through coordinator
            state = self.coordinator.get_state(self._serial)
            if state:
                state["theme"] = option
                self.coordinator.async_set_updated_data(self.coordinator.data)
            self.async_write_ha_state()
        except Exception as err:
            _LOGGER.error("Failed to set color theme: %s", err)
            raise


class MachineSetting(SageCoffeeEntity, SelectEntity):
    """Optional machine controls. Only a report changes the displayed value."""

    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, appliance, key: str) -> None:
        super().__init__(coordinator, appliance)
        self._attr_translation_key = key
        self._attr_unique_id = f"{self._serial}_{key}"
        self._auto_off = key == "auto_off_after"
        self._attr_options = (
            ["5", "10", "15", "20"] if self._auto_off else ["celsius", "fahrenheit"]
        )
        self._attr_icon = "mdi:timer-outline" if self._auto_off else "mdi:thermometer"

    @property
    def current_option(self) -> str | None:
        state = self.coordinator.get_state(self._serial) or {}
        value = state.get("idle_time" if self._auto_off else "temperature_unit")
        if type(value) is not int:
            return None
        if self._auto_off:
            return str(value) if str(value) in self._attr_options else None
        return {0: "celsius", 1: "fahrenheit"}.get(value)

    @property
    def available(self) -> bool:
        state = self.coordinator.get_state(self._serial) or {}
        return (
            super().available
            and self.current_option is not None
            and state.get("reported_state") in ("warming", "ready")
        )

    async def async_select_option(self, option: str) -> None:
        if option not in self._attr_options or not self.available:
            raise ServiceValidationError(
                "Choose a supported option while the machine is awake"
            )
        try:
            if self._auto_off:
                await self.coordinator.client.set_auto_off_minutes(
                    int(option), self._serial
                )
            else:
                await self.coordinator.client.set_temperature_unit(option, self._serial)
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="setting_failed"
            ) from err
