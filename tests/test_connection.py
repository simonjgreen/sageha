"""Test the account stream and per-machine availability through Home Assistant."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed_exact
from sagecoffee import DeviceState, StreamAuthenticationError

from custom_components import sagecoffee
from custom_components.sagecoffee.const import DOMAIN

from .conftest import MOCK_SERIAL

OTHER = "SN87654321"


def report(serial=MOCK_SERIAL, *, state="ready", fault=False):
    """Make a real library report for an awake appliance."""
    return DeviceState(
        serial_number=serial,
        raw_data={
            "reported": {
                "state": state,
                "errors": [{"code": 29120}] if fault else [],
                "cfg.default": {
                    "vol": 50,
                    "theme": "dark",
                    "work_light_brightness": 50,
                },
            }
        },
    )


@pytest.fixture
async def stream(hass, config_entry, mock_client, mock_appliance):
    """Exercise setup, callbacks, parsing, platform updates and unloading."""
    queue = asyncio.Queue()

    async def tail_state():
        while True:
            item = await queue.get()
            if isinstance(item, Exception):
                raise item
            yield item

    mock_client.tail_state = tail_state
    mock_client.get_last_state.side_effect = report
    mock_client.list_appliances.return_value = [
        mock_appliance,
        SimpleNamespace(serial_number=OTHER, model="BES995", name="Bar"),
    ]
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    changed = sagecoffee.SageCoffeeClient.call_args.kwargs["on_connection_change"]

    def read(domain, key, serial=MOCK_SERIAL):
        entity_id = er.async_get(hass).async_get_entity_id(
            domain, DOMAIN, f"{serial}_{key}"
        )
        return hass.states.get(entity_id).state

    async def send(item):
        queue.put_nowait(item)
        await hass.async_block_till_done()

    async def advance(seconds):
        async_fire_time_changed_exact(
            hass, dt_util.utcnow() + timedelta(seconds=seconds)
        )
        await hass.async_block_till_done()

    yield SimpleNamespace(change=changed, read=read, send=send, advance=advance)
    if config_entry.state == sagecoffee.ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(config_entry.entry_id)


async def test_brief_outage_and_idle_connection(stream):
    """Cache reads, socket changes and long idle periods are not new reports."""
    read = stream.read
    assert read("binary_sensor", "cloud_connected") == "unknown"
    assert read("sensor", "last_report") == "unknown"
    stream.change(True)
    assert read("binary_sensor", "cloud_connected") == "on"
    await stream.send(report())
    last = read("sensor", "last_report")
    assert dt_util.parse_datetime(last)
    stream.change(False)
    assert read("binary_sensor", "cloud_connected") == "off"
    await stream.advance(59)
    assert read("switch", "power") == "on"
    stream.change(True)
    await stream.advance(3600)
    assert read("sensor", "state") == "ready"
    assert read("sensor", "last_report") == last


async def test_sustained_outage_and_independent_recovery(stream):
    """Require a fresh report from each serial without replaying a fault."""
    read = stream.read
    stream.change(True)
    await stream.send(report(fault=True))
    await stream.send(report(OTHER))
    event = read("event", "water_fault")
    assert dt_util.parse_datetime(event)
    last = read("sensor", "last_report")
    live = [
        ("switch", "power"),
        ("sensor", "state"),
        ("binary_sensor", "low_water"),
        ("select", "color_theme"),
        ("number", "volume"),
        ("light", "work_light"),
        ("text", "appliance_name"),
    ]
    assert all(read(*entity) != "unavailable" for entity in live)
    stream.change(False)
    await stream.advance(59)
    assert all(read(*entity) != "unavailable" for entity in live)
    stream.change(False)
    await stream.advance(61)
    assert all(read(*entity) == "unavailable" for entity in live)
    assert read("binary_sensor", "cloud_connected") == "off"
    assert read("sensor", "last_report") == last
    assert read("event", "water_fault") == event
    stream.change(True)
    assert read("binary_sensor", "cloud_connected", OTHER) == "on"
    assert read("switch", "power", OTHER) == "unavailable"
    await stream.send(
        DeviceState(serial_number=MOCK_SERIAL, raw_data={"reported": None})
    )
    assert read("sensor", "last_report") == last
    assert read("switch", "power") == "unavailable"
    await stream.send(report(fault=True))
    assert all(read(*entity) != "unavailable" for entity in live)
    assert read("event", "water_fault") == event
    assert read("switch", "power", OTHER) == "unavailable"
    await stream.send(report(OTHER, state="asleep"))
    assert read("switch", "power", OTHER) == "off"


@pytest.mark.parametrize("state", [None, 42, "unexpected"])
async def test_unknown_power(stream, state):
    """Missing or unexpected state is not evidence of sleep."""
    stream.change(True)
    await stream.send(report(state=state))
    assert stream.read("switch", "power") == "unknown"


async def test_auth_failure(stream, config_entry, hass):
    """A terminal authentication failure disconnects the stream and starts reauth."""
    stream.change(True)
    with patch.object(
        type(config_entry), "async_start_reauth", autospec=True
    ) as reauth:
        await stream.send(StreamAuthenticationError("expired"))
        reauth.assert_called_once_with(config_entry, hass)
    assert stream.read("binary_sensor", "cloud_connected") == "off"
    await stream.advance(61)
    assert stream.read("switch", "power") == "unavailable"


async def test_unload_during_grace(stream, config_entry, hass):
    """An initial connection failure can be unloaded without leaving a timer."""
    stream.change(False)
    coordinator = config_entry.runtime_data
    assert coordinator._cancel_grace
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert coordinator._cancel_grace is None
    stream.change(False)
    assert coordinator._cancel_grace is None
