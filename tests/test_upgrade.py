"""Protect the pre-RC registry identities and user choices."""

import json
from pathlib import Path
from types import SimpleNamespace

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er

from .conftest import MOCK_SERIAL
from .test_connection import OTHER, report

BASELINE = Path(__file__).parent / "fixtures/v1_5_0_registry.json"


async def test_upgrade(hass, config_entry, mock_client, mock_appliance):
    """Exercise a two-machine account with customizations made before reload."""
    mock_client.list_appliances.side_effect = lambda: [
        mock_appliance,
        SimpleNamespace(serial_number=OTHER, model="BES995", name="Bar"),
    ]
    mock_client.get_last_state.side_effect = report
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)

    def entries():
        return {
            e.unique_id: e
            for e in er.async_entries_for_config_entry(registry, config_entry.entry_id)
        }

    def snapshot(serial):
        return {
            uid.removeprefix(serial + "_"): [
                e.domain,
                e.disabled_by,
                e.entity_category,
                e.original_device_class,
                e.unit_of_measurement,
                e.translation_key,
            ]
            for uid, e in entries().items()
            if uid.startswith(serial + "_")
        }

    baseline = json.loads(BASELINE.read_text())
    assert len(baseline) == 29
    for serial in (MOCK_SERIAL, OTHER):
        actual = snapshot(serial)
        assert {key: actual[key] for key in baseline} == baseline
        for key in actual.keys() - baseline.keys():
            assert actual[key][1] == "integration"
    for action in ("set_wake_schedule", "disable_wake_schedule"):
        assert hass.services.has_service("sagecoffee", action)

    def customize(key, **changes):
        registry.async_update_entity(
            entries()[f"{MOCK_SERIAL}_{key}"].entity_id, **changes
        )

    area = ar.async_get(hass).async_create("Pantry")
    customize(
        "power", new_entity_id="switch.my_coffee", name="My coffee", area_id=area.id
    )
    customize("brew_temp", hidden_by=er.RegistryEntryHider.USER)
    customize("steam_temp", disabled_by=er.RegistryEntryDisabler.USER)
    customize("errors_count", disabled_by=None)
    before = entries()
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    after = entries()
    assert before.keys() == after.keys()
    for uid, old in before.items():
        for attr in (
            "entity_id",
            "device_id",
            "area_id",
            "name",
            "hidden_by",
            "disabled_by",
        ):
            assert getattr(after[uid], attr) == getattr(old, attr)
    assert hass.states.get("switch.my_coffee").state == "on"
    for method in (
        mock_client.wake,
        mock_client.sleep,
        mock_client.set_wake_schedule,
        mock_client.disable_wake_schedule,
    ):
        method.assert_not_called()
    assert await hass.config_entries.async_unload(config_entry.entry_id)
