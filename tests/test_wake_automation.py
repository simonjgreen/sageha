"""Exercise a refused wake in Home Assistant's actual script engine."""

import pytest
from homeassistant.core import Context, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.script import Script
from sagecoffee.capabilities import RemoteWakeDisabledError

from .conftest import MOCK_SERIAL
from .test_connection import stream as stream


@pytest.mark.parametrize("proceed", [True, False])
async def test_refused_wake_stops_sequence_unless_explicit(
    hass, stream, mock_client, proceed
):
    ran = []

    @callback
    def mark(call):
        ran.append(True)

    hass.services.async_register("test", "marker", mark)
    mock_client.wake.side_effect = RemoteWakeDisabledError()
    entity = er.async_get(hass).async_get_entity_id(
        "switch", "sagecoffee", f"{MOCK_SERIAL}_power"
    )
    seq = cv.SCRIPT_SCHEMA(
        [
            {
                "action": "switch.turn_on",
                "target": {"entity_id": entity},
                "continue_on_error": proceed,
            },
            {"action": "test.marker"},
        ]
    )
    script = Script(hass, seq, "Simulated wake", "test")
    if proceed:
        await script.async_run(context=Context())
    else:
        with pytest.raises(HomeAssistantError):
            await script.async_run(context=Context())
    assert ran == ([True] if proceed else [])
    mock_client.wake.assert_awaited_once_with(MOCK_SERIAL)
    mock_client.sleep.assert_not_called()
