"""Water fault events must represent new cloud indications only."""

from datetime import datetime
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sagecoffee.const import DOMAIN
from custom_components.sagecoffee.water_fault import decode_errors

from .conftest import MOCK_SERIAL
from .test_coordinator import make_device_state


def test_unknown_codes_are_logged_even_after_a_fault(caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.DEBUG, logger="custom_components.sagecoffee.water_fault"):
        assert decode_errors([{"code": 29120}, {"code": "77777"}, {}]) == (
            True, [29120, 77777]
        )
    assert "77777" in caplog.text
    assert "29120" not in caplog.text


@pytest.mark.parametrize("cached", [True, False])
async def test_first_fault_is_a_baseline(
    hass: HomeAssistant,
    mock_client: MagicMock,
    config_entry: MockConfigEntry,
    cached: bool,
) -> None:
    """Neither a cached fault nor a first push on startup is a rising edge."""
    fault = make_device_state({"errors": [{"code": 29120}]})
    if cached:
        mock_client.get_last_state.return_value = fault
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data
    event_id = er.async_get(hass).async_get_entity_id(
        "event", DOMAIN, f"{MOCK_SERIAL}_water_fault"
    )
    for report in (fault, make_device_state({}), fault):
        coordinator._update_state_from_device(report)
        coordinator.async_set_updated_data(coordinator._states)
        await hass.async_block_till_done()
        assert hass.states.get(event_id).state == STATE_UNKNOWN


async def test_water_event_and_diagnostic(
    hass: HomeAssistant,
    mock_client: MagicMock,
    config_entry: MockConfigEntry,
    mock_appliance: SimpleNamespace,
) -> None:
    """Sticky faults, gaps, other devices and errors do not rearm the event."""
    other = SimpleNamespace(serial_number="OTHER", name="Office", model="BES995")
    mock_client.list_appliances.return_value = [mock_appliance, other]
    mock_client.get_last_state.side_effect = lambda serial: make_device_state(
        {"errors": []}, serial_number=serial
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    sensor_id = registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{MOCK_SERIAL}_low_water"
    )
    event_id = registry.async_get_entity_id("event", DOMAIN, f"{MOCK_SERIAL}_water_fault")
    other_id = registry.async_get_entity_id("event", DOMAIN, "OTHER_water_fault")
    assert registry.async_get(event_id).device_id == registry.async_get(sensor_id).device_id
    assert hass.states.get(event_id).attributes["friendly_name"].endswith("Water fault")
    assert hass.states.get(event_id).state == STATE_UNKNOWN
    coordinator = config_entry.runtime_data

    async def push(errors, serial=MOCK_SERIAL):
        coordinator._update_state_from_device(
            make_device_state({"errors": errors}, serial_number=serial)
        )
        coordinator.async_set_updated_data(coordinator._states)
        await hass.async_block_till_done()

    await push([{"code": "29120"}, {"code": 77777}])
    first = hass.states.get(event_id)
    assert first.state != STATE_UNKNOWN
    assert first.attributes["event_type"] == "water_fault"
    assert first.attributes["error_codes"] == [29120, 77777]
    assert hass.states.get(other_id).state == STATE_UNKNOWN
    sensor = hass.states.get(sensor_id)
    assert sensor.state == STATE_ON
    assert sensor.attributes["error_codes"] == [29120, 77777]
    reported_at = sensor.attributes["reported_at"]
    assert datetime.fromisoformat(reported_at).tzinfo is not None

    await push([{"code": 29120}], "OTHER")
    assert hass.states.get(other_id).state != STATE_UNKNOWN
    await push(None)
    assert hass.states.get(sensor_id).state == STATE_UNAVAILABLE
    await push([{}, {"code": 31102}])
    assert hass.states.get(sensor_id).attributes["reported_at"] == reported_at
    assert hass.states.get(sensor_id).attributes["error_codes"] == [31102]
    assert hass.states.get(event_id) == first

    coordinator.async_set_update_error(UpdateFailed("Disconnected"))
    assert hass.states.get(event_id).state == STATE_UNAVAILABLE
    await push([{"code": 31102}])
    assert hass.states.get(event_id).state == first.state
    await push([{"code": "77777"}])
    assert hass.states.get(sensor_id).state == STATE_OFF
    assert hass.states.get(sensor_id).attributes["reported_at"] is None
    assert hass.states.get(event_id).state == first.state
    await push([{"code": "31102"}])
    assert hass.states.get(event_id).state > first.state
    assert hass.states.get(event_id).attributes["error_codes"] == [31102]
