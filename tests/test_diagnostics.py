"""No arbitrary payloads or personal identifiers in support data."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

from custom_components.sagecoffee.diagnostics import async_get_config_entry_diagnostics


async def test_allowlist(mock_appliance):
    coordinator = Mock(appliances=[mock_appliance], cloud_connected=True)
    coordinator.get_state.return_value = {
        "firmware": {"sompro_image": "2.13.11", "wifi": "secret", "mcu0": "secret"},
        "reported_state": "asleep",
        "remote_wake": False,
        "error_codes": [29120, 77],
        "wake_schedule": [{"label": "secret"}],
        "token": "secret",
        "name": "secret",
    }
    result = await async_get_config_entry_diagnostics(
        None, SimpleNamespace(runtime_data=coordinator)
    )
    dumped = json.dumps(result)
    assert all(
        v not in dumped for v in ["secret", mock_appliance.serial_number, "Kitchen"]
    )
    assert "2.13.11" in dumped and "Tank empty or missing" in dumped and "77" in dumped
