"""The Sage Coffee integration."""

from __future__ import annotations

import asyncio
import logging
from time import monotonic
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import httpx_client
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util import ssl as ssl_util

from sagecoffee import Appliance, SageCoffeeClient, StreamAuthenticationError
from sagecoffee.auth import DEFAULT_CLIENT_ID

from .const import (
    BOILER_BREW,
    CONF_BRAND,
    CONF_MACHINE_TYPE_LEGACY,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    MACHINE_TYPE_SAGE,
    PLATFORMS,
)
from .water_fault import decode_errors
from .warmup import WarmUp
from .live_activity import Activities

_LOGGER = logging.getLogger(__name__)

DISCONNECT_GRACE_SECONDS = 60

SERVICE_REMOVE_WAKE_SCHEDULE = "remove_wake_schedule"
SERVICE_SET_WAKE_SCHEDULE = "set_wake_schedule"
SERVICE_DISABLE_WAKE_SCHEDULE = "disable_wake_schedule"

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_SERIAL = "serial"
ATTR_HOURS = "hours"
ATTR_MINUTES = "minutes"
ATTR_DAYS = "days"
ATTR_ENABLED = "enabled"

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
SCHEDULE_DAYS = [vol.In(WEEKDAYS)]

SET_WAKE_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SERIAL): cv.string,
        vol.Required(ATTR_HOURS): vol.Range(min=0, max=23),
        vol.Required(ATTR_MINUTES): vol.Range(min=0, max=59),
        vol.Optional(ATTR_DAYS): SCHEDULE_DAYS,
        vol.Optional(ATTR_ENABLED, default=True): cv.boolean,
    }
)

DISABLE_WAKE_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SERIAL): cv.string,
        vol.Inclusive(ATTR_HOURS, "time"): vol.Range(min=0, max=23),
        vol.Inclusive(ATTR_MINUTES, "time"): vol.Range(min=0, max=59),
        vol.Optional(ATTR_DAYS): SCHEDULE_DAYS,
    }
)


def _whole_number(value: Any) -> int:
    if type(value) not in (int, float) or not float(value).is_integer():
        raise vol.Invalid("Provide a whole number")
    return int(value)


REMOVE_WAKE_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SERIAL): cv.string,
        vol.Required(ATTR_HOURS): vol.All(_whole_number, vol.Range(min=0, max=23)),
        vol.Required(ATTR_MINUTES): vol.All(_whole_number, vol.Range(min=0, max=59)),
        vol.Optional(ATTR_DAYS): vol.All(
            SCHEDULE_DAYS, vol.Length(min=1), vol.Unique()
        ),
    }
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type SageCoffeeConfigEntry = ConfigEntry[SageCoffeeCoordinator]


class SageCoffeeCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator for managing Sage Coffee WebSocket connection and state updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: SageCoffeeClient,
        appliances: list[Appliance],
        config_entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=None,  # We use WebSocket push, not polling
            config_entry=config_entry,
        )
        self.client = client
        self.appliances = appliances
        self._ws_task: asyncio.Task | None = None
        self._states: dict[str, Any] = {}
        self.cloud_connected: bool | None = None
        self.last_report: dict[str, datetime] = {}
        self._stale: set[str] = set()
        self._cancel_grace: Callable[[], None] | None = None
        self._stopping = False
        self.warmups = {
            a.serial_number: WarmUp()
            for a in appliances
            if a.model in ("BES995", "SES995")
        }
        self.activities = Activities(hass, config_entry.entry_id, config_entry.options)

    @callback
    def connection_changed(self, connected: bool) -> None:
        """Show stream changes immediately, but debounce loss of device data."""
        if self._stopping or self.cloud_connected == connected:
            return
        self.cloud_connected = connected
        if connected:
            # An expired outage still needs a new report from each machine.
            self._cancel_disconnect_timer()
        else:
            for tracker in self.warmups.values():
                tracker.disconnect()
            self._cancel_grace = async_call_later(
                self.hass, DISCONNECT_GRACE_SECONDS, self._disconnect_expired
            )
        self.async_update_listeners()

    @callback
    def _cancel_disconnect_timer(self) -> None:
        if self._cancel_grace:
            self._cancel_grace()
            self._cancel_grace = None

    @callback
    def _disconnect_expired(self, now: datetime) -> None:
        """Invalidate live readings after a continuous stream outage."""
        self._cancel_grace = None
        if self.cloud_connected or self._stopping:
            return
        for serial in self.warmups:
            self.activities.clear(serial)
        self._stale.update(a.serial_number for a in self.appliances)
        self.async_update_listeners()

    def appliance_available(self, serial: str) -> bool:
        """Keep each machine unavailable until its own report arrives."""
        return serial not in self._stale

    async def _async_update_data(self) -> dict[str, Any]:
        """Return the current cached state data."""
        return self._states

    def _update_state_from_device(self, state: Any) -> None:
        """Update internal state from a DeviceState object."""
        serial = state.serial_number
        reported = state.raw_data.get("reported", {})
        cfg = reported.get("cfg")
        cfg_default = cfg.get("default", {}) if isinstance(cfg, dict) else {}
        if not isinstance(cfg_default, dict):
            cfg_default = {}
        if not cfg_default:
            cfg_default = reported.get("cfg.default", {})
            if not isinstance(cfg_default, dict):
                cfg_default = {}
        pairing = reported.get("pairing", {})
        if not isinstance(pairing, dict):
            pairing = {}
        raw_schedule = cfg_default.get("wake_schedule")
        water_fault, error_codes = decode_errors(reported.get("errors"))
        # Only a conclusive clear ends the current fault, even across bad reports.
        reported_at = self._states.get(serial, {}).get("water_fault_reported_at")
        if water_fault is False:
            reported_at = None
        elif water_fault and reported_at is None:
            reported_at = dt_util.utcnow().isoformat()

        self._states[serial] = {
            "reported_state": (
                state.reported_state if isinstance(state.reported_state, str) else None
            ),
            "desired_state": state.desired_state,
            "state_report_version": state.version,
            "reported_version": reported.get("version"),
            "model": reported.get("model"),
            "boiler_temps": [
                {"id": b.id, "cur_temp": b.current_temp, "temp_sp": b.target_temp}
                for b in (state.boiler_temps or [])
            ],
            "grind_size": state.grind_size,
            "theme": cfg_default.get("theme"),
            "brightness": cfg_default.get("brightness"),
            "work_light_brightness": cfg_default.get("work_light_brightness"),
            "volume": cfg_default.get("vol"),
            "idle_time": cfg_default.get("idle_time"),
            "temperature_unit": cfg_default.get("temp_unit"),
            "timezone": cfg_default.get("timezone"),
            "remote_wake": pairing.get(
                "remote_wake", cfg_default.get("remote_wake_enable")
            ),
            "last_paired": pairing.get("last_paired"),
            "wake_schedule_raw": raw_schedule,
            "wake_schedule": [s for s in raw_schedule if isinstance(s, dict)]
            if isinstance(raw_schedule, list)
            else [],
            "firmware": reported.get("firmware", {}),
            "errors": reported.get("errors"),
            "error_codes": error_codes,
            "water_fault": water_fault,
            "water_fault_reported_at": reported_at,
        }

    async def async_start_websocket(self) -> None:
        """Start the WebSocket listener task."""
        self._stopping = False
        # Fetch initial state for all appliances (get_last_state is sync, run in executor)
        for appliance in self.appliances:
            serial = appliance.serial_number
            try:
                state = await self.hass.async_add_executor_job(
                    self.client.get_last_state, serial
                )
                if state:
                    self._update_state_from_device(state)
                    _LOGGER.debug(
                        "Got initial state for %s: %s", serial, state.reported_state
                    )
            except Exception as err:
                _LOGGER.warning("Failed to get initial state for %s: %s", serial, err)

        # Notify entities of initial state
        if self._states:
            self.async_set_updated_data(self._states)

        if self._ws_task is None or self._ws_task.done():
            self._ws_task = self.hass.async_create_background_task(
                self._websocket_listener(),
                name="sagecoffee_websocket",
            )

    async def _websocket_listener(self) -> None:
        """Listen for WebSocket state updates."""
        _LOGGER.debug("Starting WebSocket listener")
        try:
            async for state in self.client.tail_state():
                _LOGGER.debug(
                    "Received state update for %s: %s",
                    state.serial_number,
                    state.reported_state,
                )
                try:
                    self._update_state_from_device(state)
                except (AttributeError, TypeError, ValueError):
                    _LOGGER.warning("Ignoring malformed appliance report")
                    continue
                # Cached initial state and local command echoes are not reports.
                serial = state.serial_number
                if tracker := self.warmups.get(serial):
                    brew = next(
                        (
                            b
                            for b in self._states[serial]["boiler_temps"]
                            if str(b["id"]) == str(BOILER_BREW)
                        ),
                        {},
                    )
                    tracker.update(
                        state.reported_state,
                        brew.get("cur_temp"),
                        brew.get("temp_sp"),
                        monotonic(),
                    )
                    self.activities.update(
                        serial, state.reported_state, tracker.progress
                    )
                self.last_report[serial] = dt_util.utcnow()
                self._stale.discard(state.serial_number)
                self.async_set_updated_data(self._states)
        except asyncio.CancelledError:
            _LOGGER.debug("WebSocket listener cancelled")
            raise
        except Exception as err:
            if _is_auth_error(err):
                _LOGGER.error(
                    "Authentication failure detected, requesting re-auth: %s", err
                )
                self.config_entry.async_start_reauth(self.hass)
            else:
                _LOGGER.exception("WebSocket error: %s", err)
        finally:
            # Transient reconnects are handled inside sagecoffee.tail_state().
            self.connection_changed(False)

    async def async_stop_websocket(self) -> None:
        """Stop the WebSocket listener task."""
        self._stopping = True
        self._cancel_disconnect_timer()
        if self._ws_task and not self._ws_task.done():
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass
        self._ws_task = None
        await self.activities.stop()
        self.last_report.clear()
        self._stale.clear()
        # Clear stored states and appliances to prevent memory leaks
        self._states.clear()
        self.appliances.clear()

    def get_state(self, serial: str) -> dict[str, Any] | None:
        """Get the current state for an appliance."""
        return self._states.get(serial)


def _is_auth_error(err: Exception) -> bool:
    """Return True if the exception indicates an authentication failure."""
    if isinstance(err, StreamAuthenticationError):
        return True
    if isinstance(err, httpx.HTTPStatusError):
        return err.response.status_code in (401, 403) or (
            err.response.status_code == 400 and err.request.url.path == "/oauth/token"
        )
    if isinstance(err, ValueError) and "token" in str(err).lower():
        return True
    return False


def _schedule_cron(call: ServiceCall) -> str:
    """Build the appliance expression with Monday numbered 1 and Sunday 7."""
    days = call.data.get(ATTR_DAYS)
    day_field = ",".join(str(WEEKDAYS.index(d) + 1) for d in days) if days else "*"
    return f"{call.data[ATTR_MINUTES]} {call.data[ATTR_HOURS]} * * {day_field}"


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the Sage Coffee integration."""

    def client_for(serial: str) -> SageCoffeeClient:
        """Find the loaded account that owns this appliance."""
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            coordinator: SageCoffeeCoordinator = entry.runtime_data
            if any(a.serial_number == serial for a in coordinator.appliances):
                return coordinator.client
        raise ServiceValidationError(f"Appliance {serial} not found")

    async def set_wake_schedule(call: ServiceCall) -> None:
        """Add a schedule or toggle the matching entry."""
        serial = call.data[ATTR_SERIAL]
        client = client_for(serial)
        try:
            await client.set_wake_schedule(
                cron=_schedule_cron(call),
                enabled=call.data[ATTR_ENABLED],
                serial=serial,
            )
        except Exception as err:
            raise HomeAssistantError(f"Failed to set wake schedule: {err}") from err

    async def disable_wake_schedule(call: ServiceCall) -> None:
        """Disable a specific schedule, or all schedules for legacy serial-only calls."""
        serial = call.data[ATTR_SERIAL]
        client = client_for(serial)
        if ATTR_DAYS in call.data and ATTR_HOURS not in call.data:
            raise ServiceValidationError(
                "Provide hours and minutes when specifying days"
            )
        cron = _schedule_cron(call) if ATTR_HOURS in call.data else None
        try:
            await client.disable_wake_schedule(serial=serial, cron=cron)
        except Exception as err:
            raise HomeAssistantError(f"Failed to disable wake schedule: {err}") from err

    async def remove_wake_schedule(call: ServiceCall) -> None:
        """Require an exact target and one loaded owner for destructive edits."""
        serial = call.data[ATTR_SERIAL]
        owners = [
            entry.runtime_data.client
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
            for appliance in entry.runtime_data.appliances
            if appliance.serial_number == serial
        ]
        if len(owners) != 1:
            raise ServiceValidationError(
                "Select one machine on a single loaded account"
            )
        try:
            await owners[0].remove_wake_schedule(_schedule_cron(call), serial=serial)
        except (ValueError, TimeoutError) as err:
            raise HomeAssistantError(str(err)) from err
        except Exception as err:
            raise HomeAssistantError(
                "Could not confirm removal. Check the schedule in the app."
            ) from err

    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_WAKE_SCHEDULE,
        remove_wake_schedule,
        schema=REMOVE_WAKE_SCHEDULE_SCHEMA,
    )

    # Register services
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_WAKE_SCHEDULE,
        set_wake_schedule,
        schema=SET_WAKE_SCHEDULE_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_DISABLE_WAKE_SCHEDULE,
        disable_wake_schedule,
        schema=DISABLE_WAKE_SCHEDULE_SCHEMA,
    )

    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate an old config entry to the current schema."""
    _LOGGER.debug("Migrating configuration from version %s", entry.version)

    if entry.version > 2:
        # Downgraded from a newer version of the integration, nothing we can do
        return False

    if entry.version == 1:
        # Version 1 stored the brand under "machine_type" (renamed in 1.3.0).
        # Entries created before the rename leave "brand" unset, which used to
        # send a None app identifier to the API and fail with an opaque error.
        data = {**entry.data}
        brand = (
            data.pop(CONF_MACHINE_TYPE_LEGACY, None)
            or data.get(CONF_BRAND)
            or MACHINE_TYPE_SAGE
        )
        data[CONF_BRAND] = brand

        hass.config_entries.async_update_entry(entry, data=data, version=2)
        _LOGGER.debug("Migrated config entry to version 2 with brand %s", brand)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: SageCoffeeConfigEntry) -> bool:
    """Set up Sage Coffee from a config entry."""
    refresh_token = entry.data.get(CONF_REFRESH_TOKEN)

    if not refresh_token:
        raise ConfigEntryAuthFailed("No refresh token available")

    # Get Home Assistant's pre-configured httpx client and SSL context
    http_client = httpx_client.get_async_client(hass)
    # Run SSL context creation in executor to avoid blocking the event loop
    # (load_verify_locations performs blocking I/O loading certificate bundles)
    ssl_context = await hass.async_add_executor_job(ssl_util.client_context)

    brand = entry.data.get(CONF_BRAND) or MACHINE_TYPE_SAGE

    @callback
    def connection_changed(connected: bool) -> None:
        # The stream starts only after the coordinator has been constructed.
        coordinator.connection_changed(connected)

    client = SageCoffeeClient(
        client_id=DEFAULT_CLIENT_ID,
        refresh_token=refresh_token,
        app=brand,
        httpx_client=http_client,
        ssl_context=ssl_context,
        on_connection_change=connection_changed,
    )
    await client.__aenter__()

    try:
        # Discover appliances
        appliances = await client.list_appliances()

    # Home Assistant control-flow exceptions describe what actually happened, so
    # let them through untouched rather than relabelling them as connectivity
    # failures (see #56).
    except (ConfigEntryNotReady, ConfigEntryAuthFailed):
        await client.__aexit__(None, None, None)
        raise
    except Exception as err:
        _LOGGER.error(
            "Failed to connect to Sage Coffee API: %s: %s", type(err).__name__, err
        )
        await client.__aexit__(None, None, None)
        if _is_auth_error(err):
            raise ConfigEntryAuthFailed("Sage Coffee credentials rejected") from err
        raise ConfigEntryNotReady from err

    # An empty list is a successful response, not a connection failure, so it is
    # checked outside the handler above and reported as its own condition.
    if not appliances:
        _LOGGER.error(
            "No appliances found for brand '%s'. This usually means the selected "
            "brand does not match the account the machine is paired to - check "
            "which app (Sage or Breville) the machine was set up in and "
            "reconfigure the integration if it differs",
            brand,
        )
        await client.__aexit__(None, None, None)
        raise ConfigEntryNotReady(f"No appliances found for brand '{brand}'")

    _LOGGER.debug("Found %d appliances", len(appliances))

    # Create coordinator
    coordinator = SageCoffeeCoordinator(hass, client, appliances, entry)

    # Store coordinator in entry runtime data
    entry.runtime_data = coordinator

    # Start WebSocket listener
    await coordinator.async_start_websocket()

    # Set up platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: SageCoffeeConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: SageCoffeeCoordinator = entry.runtime_data

    # Stop WebSocket
    await coordinator.async_stop_websocket()

    # Close client
    try:
        await coordinator.client.__aexit__(None, None, None)
    except Exception as err:
        _LOGGER.warning("Error closing client: %s", err)

    # Unload platforms
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
