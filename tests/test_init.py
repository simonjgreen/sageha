"""Tests for integration setup, config entry migration, and services."""

from unittest.mock import MagicMock

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.sagecoffee import async_migrate_entry
from custom_components.sagecoffee.const import (
    CONF_BRAND,
    CONF_MACHINE_TYPE_LEGACY,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    MACHINE_TYPE_BREVILLE,
    MACHINE_TYPE_SAGE,
)

from .conftest import MOCK_SERIAL


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> bool:
    """Set up the given entry and settle the event loop."""
    result = await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return result


async def test_setup_and_unload(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A successful setup loads the entry, creates entities, and unloads cleanly."""
    assert await setup_entry(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    # Each platform registered entities with the serial-prefixed unique ID scheme.
    registry = er.async_get(hass)
    unique_ids = {
        e.unique_id
        for e in er.async_entries_for_config_entry(registry, config_entry.entry_id)
    }
    assert f"{MOCK_SERIAL}_power" in unique_ids
    assert f"{MOCK_SERIAL}_state" in unique_ids
    assert f"{MOCK_SERIAL}_work_light" in unique_ids
    assert len(unique_ids) == len(
        er.async_entries_for_config_entry(registry, config_entry.entry_id)
    ), "duplicate unique IDs registered"

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_client.__aexit__.assert_awaited()


async def test_setup_without_refresh_token_starts_reauth(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """A stored entry with no refresh token fails auth rather than retrying."""
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, data={CONF_BRAND: MACHINE_TYPE_SAGE}
    )
    entry.add_to_hass(hass)

    assert not await setup_entry(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(
        flow["context"]["source"] == "reauth"
        for flow in hass.config_entries.flow.async_progress()
    )


async def test_connection_failure_retries(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A generic API failure is a retry (ConfigEntryNotReady), and closes the client."""
    mock_client.list_appliances.side_effect = Exception("connection refused")

    assert not await setup_entry(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_client.__aexit__.assert_awaited_once()


async def test_auth_failure_is_not_relabelled_as_retry(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """ConfigEntryAuthFailed from the client passes through untouched (#56)."""
    mock_client.list_appliances.side_effect = ConfigEntryAuthFailed("token revoked")

    assert not await setup_entry(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    mock_client.__aexit__.assert_awaited_once()


async def test_no_appliances_is_not_a_connection_failure(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """An empty appliance list retries with the brand-mismatch reason (#56)."""
    mock_client.list_appliances.side_effect = None
    mock_client.list_appliances.return_value = []

    assert not await setup_entry(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert "No appliances found" in str(config_entry.reason)
    mock_client.__aexit__.assert_awaited_once()


async def test_migrate_v1_machine_type_to_brand(hass: HomeAssistant) -> None:
    """Version 1 entries storing machine_type are migrated to brand (#54)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        data={
            CONF_REFRESH_TOKEN: "token",
            CONF_MACHINE_TYPE_LEGACY: MACHINE_TYPE_BREVILLE,
        },
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    assert entry.version == 2
    assert entry.data == {
        CONF_REFRESH_TOKEN: "token",
        CONF_BRAND: MACHINE_TYPE_BREVILLE,
    }


async def test_migrate_v1_without_brand_defaults_to_sage(hass: HomeAssistant) -> None:
    """Version 1 entries with neither key default to Sage rather than None (#54)."""
    entry = MockConfigEntry(
        domain=DOMAIN, version=1, data={CONF_REFRESH_TOKEN: "token"}
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    assert entry.version == 2
    assert entry.data[CONF_BRAND] == MACHINE_TYPE_SAGE


async def test_migrate_from_newer_version_fails(hass: HomeAssistant) -> None:
    """Entries from a newer integration version cannot be migrated down."""
    entry = MockConfigEntry(domain=DOMAIN, version=3, data={})
    entry.add_to_hass(hass)

    assert not await async_migrate_entry(hass, entry)
    assert entry.version == 3


async def test_migrate_current_version_is_untouched(hass: HomeAssistant) -> None:
    """Current-version entries pass through migration unchanged."""
    data = {CONF_REFRESH_TOKEN: "token", CONF_BRAND: MACHINE_TYPE_SAGE}
    entry = MockConfigEntry(domain=DOMAIN, version=2, data=data)
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    assert entry.version == 2
    assert entry.data == data


async def test_set_wake_schedule_builds_cron(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Day names are converted to the device's 1=Mon…7=Sun cron numbering."""
    assert await setup_entry(hass, config_entry)

    await hass.services.async_call(
        DOMAIN,
        "set_wake_schedule",
        {
            "serial": MOCK_SERIAL,
            "hours": 6,
            "minutes": 30,
            "days": ["mon", "sat", "sun"],
        },
        blocking=True,
    )

    mock_client.set_wake_schedule.assert_awaited_once_with(
        cron="30 6 * * 1,6,7", enabled=True, serial=MOCK_SERIAL
    )


async def test_set_wake_schedule_without_days_means_every_day(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Omitting days produces a wildcard day field."""
    assert await setup_entry(hass, config_entry)

    await hass.services.async_call(
        DOMAIN,
        "set_wake_schedule",
        {"serial": MOCK_SERIAL, "hours": 7, "minutes": 0, "enabled": False},
        blocking=True,
    )

    mock_client.set_wake_schedule.assert_awaited_once_with(
        cron="0 7 * * *", enabled=False, serial=MOCK_SERIAL
    )


async def test_set_wake_schedule_unknown_serial(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """An unknown serial raises a validation error rather than a crash."""
    assert await setup_entry(hass, config_entry)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "set_wake_schedule",
            {"serial": "NOPE", "hours": 6, "minutes": 30},
            blocking=True,
        )
    mock_client.set_wake_schedule.assert_not_awaited()


@pytest.mark.parametrize(
    ("fields", "cron"),
    [
        ({}, None),
        ({"hours": 0, "minutes": 0}, "0 0 * * *"),
        ({"hours": 7, "minutes": 30, "days": ["sat", "sun"]}, "30 7 * * 6,7"),
    ],
)
async def test_disable_wake_schedule_targets(
    hass: HomeAssistant,
    mock_client: MagicMock,
    config_entry: MockConfigEntry,
    fields: dict,
    cron: str | None,
) -> None:
    """Serial alone disables all. A time targets just one schedule."""
    assert await setup_entry(hass, config_entry)
    await hass.services.async_call(
        DOMAIN,
        "disable_wake_schedule",
        {"serial": MOCK_SERIAL, **fields},
        blocking=True,
    )
    mock_client.disable_wake_schedule.assert_awaited_once_with(
        serial=MOCK_SERIAL, cron=cron
    )
    mock_client.set_coffee_params.assert_not_awaited()


@pytest.mark.parametrize(
    "fields",
    [{"hours": 6}, {"minutes": 0}, {"days": ["mon"]}, {"hours": 24, "minutes": 0}],
)
async def test_invalid_target_never_disables_all(
    hass: HomeAssistant,
    mock_client: MagicMock,
    config_entry: MockConfigEntry,
    fields: dict,
) -> None:
    """A partial selector must never be interpreted as a serial-only request."""
    assert await setup_entry(hass, config_entry)
    with pytest.raises((ServiceValidationError, vol.Invalid)):
        await hass.services.async_call(
            DOMAIN,
            "disable_wake_schedule",
            {"serial": MOCK_SERIAL, **fields},
            blocking=True,
        )
    mock_client.disable_wake_schedule.assert_not_awaited()


@pytest.mark.parametrize("action", ["set_wake_schedule", "disable_wake_schedule"])
@pytest.mark.parametrize(
    "error", [TimeoutError("No report"), ValueError("Invalid schedule")]
)
async def test_schedule_read_failure(
    hass: HomeAssistant,
    mock_client: MagicMock,
    config_entry: MockConfigEntry,
    action: str,
    error: Exception,
) -> None:
    """Surface read failures and never fall back to writing the cached schedule."""
    assert await setup_entry(hass, config_entry)
    getattr(mock_client, action).side_effect = error
    with pytest.raises(HomeAssistantError, match=str(error)):
        await hass.services.async_call(
            DOMAIN,
            action,
            {"serial": MOCK_SERIAL, "hours": 7, "minutes": 30},
            blocking=True,
        )
    mock_client.set_coffee_params.assert_not_awaited()


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"hours": 6},
        {"minutes": 10},
        {"hours": 6, "minutes": 0, "days": []},
        {"hours": True, "minutes": 0},
        {"hours": 6.3, "minutes": 0},
    ],
)
async def test_remove_requires_complete_target(hass, mock_client, config_entry, fields):
    assert await setup_entry(hass, config_entry)
    with pytest.raises((vol.Invalid, ServiceValidationError)):
        await hass.services.async_call(
            DOMAIN,
            "remove_wake_schedule",
            {"serial": MOCK_SERIAL, **fields},
            blocking=True,
        )
    mock_client.remove_wake_schedule.assert_not_called()


@pytest.mark.parametrize(
    "fields,cron", [({}, "0 6 * * *"), ({"days": ["sat", "sun"]}, "0 6 * * 6,7")]
)
async def test_remove_only_matches_requested_days(
    hass, mock_client, config_entry, fields, cron
):
    assert await setup_entry(hass, config_entry)
    await hass.services.async_call(
        DOMAIN,
        "remove_wake_schedule",
        {"serial": MOCK_SERIAL, "hours": 6, "minutes": 0, **fields},
        blocking=True,
    )
    mock_client.remove_wake_schedule.assert_awaited_once_with(cron, serial=MOCK_SERIAL)
    mock_client.disable_wake_schedule.assert_not_called()
