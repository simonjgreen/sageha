"""Settings never replace existing sensors or fabricate success."""

from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.parametrize(
    "key,option,method,value",
    [
        ("auto_off_after", "10", "set_auto_off_minutes", 10),
        ("screen_temperature_unit", "fahrenheit", "set_temperature_unit", "fahrenheit"),
    ],
)
async def test_setting_select(mock_appliance, key, option, method, value):
    from custom_components.sagecoffee.select import MachineSetting

    coordinator = MagicMock()
    state = {"reported_state": "asleep", "idle_time": 20, "temperature_unit": 0}
    coordinator.get_state.return_value = state
    send = AsyncMock()
    setattr(coordinator.client, method, send)
    select = MachineSetting(coordinator, mock_appliance, key)
    assert not select.entity_registry_enabled_default and not select.available
    state["reported_state"] = "ready"
    assert select.available
    old = select.current_option
    await select.async_select_option(option)
    send.assert_awaited_once_with(value, mock_appliance.serial_number)
    assert select.current_option == old
    state.update(idle_time=10, temperature_unit=1)
    assert select.current_option == option
