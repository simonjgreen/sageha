"""Exercise the Companion integration without sending push messages."""

from unittest.mock import AsyncMock

from homeassistant.core import callback
from sagecoffee import DeviceState

from .conftest import MOCK_SERIAL
from .test_connection import OTHER  # noqa: F811
from .test_connection import stream as stream


def sample(phase="warming", temp=20, serial=MOCK_SERIAL):
    return DeviceState(
        serial_number=serial,
        raw_data={
            "reported": {
                "state": phase,
                "boiler": [{}, {"cur_temp": temp, "temp_sp": 93}],
            }
        },
    )


async def test_default_silent(hass, stream):
    notify = AsyncMock()
    hass.services.async_register("notify", "mobile_app_a", notify)
    await stream.send(sample())
    await stream.send(sample("ready"))
    notify.assert_not_called()


async def test_selected_devices(hass, config_entry, stream, mock_client):
    from custom_components.sagecoffee.live_activity import Activities

    calls = []

    @callback
    def receive(call):
        calls.append((call.service, dict(call.data)))

    for slug in ("mobile_app_a", "mobile_app_b"):
        hass.services.async_register("notify", slug, receive)
    coordinator = config_entry.runtime_data
    coordinator.activities = Activities(
        hass,
        config_entry.entry_id,
        {
            "live_activity": True,
            "phones": ["mobile_app_missing", "mobile_app_a"],
            "ready_minutes": 1,
        },
    )
    await stream.send(sample())
    await stream.send(sample())
    assert len(calls) == 1
    initial = calls[0][1]["data"]
    assert initial["live_update"] and initial["progress"] == 0
    assert MOCK_SERIAL not in str(calls)
    await stream.send(sample(serial=OTHER))
    assert calls[-1][1]["data"]["tag"] != initial["tag"]
    await stream.send(sample("ready"))
    assert calls[-1][1]["data"]["progress"] == 100
    assert calls[-1][1]["data"]["tag"] == initial["tag"]
    await stream.send(sample("asleep", serial=OTHER))
    assert calls[-1][1]["message"] == "clear_notification"
    await stream.advance(62)
    assert calls[-1][1]["message"] == "clear_notification"
    assert calls[-1][1]["data"]["tag"] == initial["tag"]
    assert {s for s, p in calls} == {"mobile_app_a"}
    mock_client.wake.assert_not_called()
    mock_client.sleep.assert_not_called()


async def test_stale_activity_cleared_after_grace(hass, config_entry, stream):
    from custom_components.sagecoffee.live_activity import Activities

    notify = AsyncMock()
    hass.services.async_register("notify", "mobile_app_a", notify)
    coordinator = config_entry.runtime_data
    coordinator.activities = Activities(
        hass, config_entry.entry_id, {"live_activity": True, "phones": ["mobile_app_a"]}
    )
    await stream.send(sample())
    stream.change(False)
    await stream.advance(61)
    assert notify.call_args.args[0].data["message"] == "clear_notification"


async def test_opt_out_during_warmup(hass, config_entry, mock_client):
    """An options reload clears the old phone and leaves new warm-ups silent."""
    import asyncio

    updates = asyncio.Queue()

    async def reports():
        while True:
            yield await updates.get()

    mock_client.tail_state = reports
    calls = []

    @callback
    def receive(call):
        calls.append(call.data)

    hass.services.async_register("notify", "mobile_app_phone", receive)
    hass.config_entries.async_update_entry(
        config_entry,
        options={
            "live_activity": True,
            "phones": ["mobile_app_phone"],
            "ready_minutes": 2,
        },
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await updates.put(sample())
    await hass.async_block_till_done()
    assert [call["message"] for call in calls] == ["Heating up"]
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"live_activity": False, "phones": [], "ready_minutes": 2},
    )
    await hass.async_block_till_done()
    assert [call["message"] for call in calls] == ["Heating up", "clear_notification"]
    assert calls[0]["data"]["tag"] == calls[1]["data"]["tag"]
    await updates.put(sample())
    await updates.put(sample("ready"))
    await hass.async_block_till_done()
    assert len(calls) == 2
    mock_client.wake.assert_not_called()
    mock_client.sleep.assert_not_called()
    assert await hass.config_entries.async_unload(config_entry.entry_id)
