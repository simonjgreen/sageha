"""Config flow for Sage Coffee integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from sagecoffee.auth import DEFAULT_CLIENT_ID, AuthClient

from .const import (
    CONF_BRAND,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    MACHINE_TYPE_BREVILLE,
    MACHINE_TYPE_SAGE,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL)
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        vol.Required(CONF_BRAND): SelectSelector(
            SelectSelectorConfig(
                options=[
                    {"label": "Sage", "value": MACHINE_TYPE_SAGE},
                    {"label": "Breville", "value": MACHINE_TYPE_BREVILLE},
                ]
            )
        ),
    }
)

STEP_TOKEN_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_REFRESH_TOKEN): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        vol.Required(CONF_BRAND): SelectSelector(
            SelectSelectorConfig(
                options=[
                    {"label": "Sage", "value": MACHINE_TYPE_SAGE},
                    {"label": "Breville", "value": MACHINE_TYPE_BREVILLE},
                ]
            )
        ),
    }
)


class SageCoffeeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sage Coffee."""

    VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SageCoffeeOptionsFlow:
        return SageCoffeeOptionsFlow()

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._refresh_token: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step - choose auth method."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["password", "token"],
        )

    async def async_step_password(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle username/password authentication."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                auth_client = AuthClient(client_id=DEFAULT_CLIENT_ID)
                tokens = await auth_client.password_realm_login(
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                )
                self._refresh_token = tokens.refresh_token

                # Use auth0 subject as unique ID to prevent duplicates
                unique_id = tokens.auth0_sub()
                if unique_id:
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()

                # Create the config entry
                return self.async_create_entry(
                    title="Sage Coffee",
                    data={
                        CONF_REFRESH_TOKEN: self._refresh_token,
                        CONF_BRAND: user_input[CONF_BRAND],
                    },
                )

            except AbortFlow:
                raise
            except Exception as err:
                _LOGGER.exception("Authentication failed: %s", err)
                errors["base"] = "invalid_auth"

        return self.async_show_form(
            step_id="password",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_token(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle refresh token authentication."""
        errors: dict[str, str] = {}

        if user_input is not None:
            refresh_token = user_input[CONF_REFRESH_TOKEN]

            try:
                # Validate the token by trying to refresh it
                auth_client = AuthClient(client_id=DEFAULT_CLIENT_ID)
                tokens = await auth_client.refresh(refresh_token)

                # Use the potentially rotated token
                self._refresh_token = tokens.refresh_token or refresh_token

                # Use auth0 subject as unique ID to prevent duplicates
                unique_id = tokens.auth0_sub()
                if unique_id:
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title="Sage Coffee",
                    data={
                        CONF_REFRESH_TOKEN: self._refresh_token,
                        CONF_BRAND: user_input[CONF_BRAND],
                    },
                )

            except AbortFlow:
                raise
            except Exception as err:
                _LOGGER.exception("Token validation failed: %s", err)
                errors["base"] = "invalid_auth"

        return self.async_show_form(
            step_id="token",
            data_schema=STEP_TOKEN_DATA_SCHEMA,
            errors=errors,
            description_placeholders={
                "bootstrap_command": "sagectl bootstrap --username your.email@example.com"
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication."""
        return self.async_show_menu(
            step_id="reauth",
            menu_options=["reauth_password", "reauth_token"],
        )

    async def async_step_reauth_password(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-authentication via email and password."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                auth_client = AuthClient(client_id=DEFAULT_CLIENT_ID)
                tokens = await auth_client.password_realm_login(
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                )
                entry = self.hass.config_entries.async_get_entry(
                    self.context["entry_id"]
                )
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        CONF_REFRESH_TOKEN: tokens.refresh_token,
                        CONF_BRAND: user_input[CONF_BRAND],
                    },
                )
            except AbortFlow:
                raise
            except Exception as err:
                _LOGGER.exception("Re-authentication failed: %s", err)
                errors["base"] = "invalid_auth"

        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        existing_brand = (
            entry.data.get(CONF_BRAND) if entry else None
        ) or MACHINE_TYPE_SAGE

        return self.async_show_form(
            step_id="reauth_password",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.EMAIL)
                    ),
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                    vol.Required(CONF_BRAND, default=existing_brand): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                {"label": "Sage", "value": MACHINE_TYPE_SAGE},
                                {"label": "Breville", "value": MACHINE_TYPE_BREVILLE},
                            ]
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_reauth_token(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-authentication via refresh token."""
        errors: dict[str, str] = {}

        if user_input is not None:
            refresh_token = user_input[CONF_REFRESH_TOKEN]
            try:
                auth_client = AuthClient(client_id=DEFAULT_CLIENT_ID)
                tokens = await auth_client.refresh(refresh_token)
                entry = self.hass.config_entries.async_get_entry(
                    self.context["entry_id"]
                )
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        CONF_REFRESH_TOKEN: tokens.refresh_token or refresh_token,
                        CONF_BRAND: user_input[CONF_BRAND],
                    },
                )
            except AbortFlow:
                raise
            except Exception as err:
                _LOGGER.exception("Re-authentication failed: %s", err)
                errors["base"] = "invalid_auth"

        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        existing_brand = (
            entry.data.get(CONF_BRAND) if entry else None
        ) or MACHINE_TYPE_SAGE

        return self.async_show_form(
            step_id="reauth_token",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REFRESH_TOKEN): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                    vol.Required(CONF_BRAND, default=existing_brand): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                {"label": "Sage", "value": MACHINE_TYPE_SAGE},
                                {"label": "Breville", "value": MACHINE_TYPE_BREVILLE},
                            ]
                        )
                    ),
                }
            ),
            errors=errors,
            description_placeholders={
                "bootstrap_command": "sagectl bootstrap --username your.email@example.com"
            },
        )


class SageCoffeeOptionsFlow(OptionsFlowWithReload):
    """Choose the Companion app recipients explicitly."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            if user_input["live_activity"] and not user_input.get("phones"):
                errors["phones"] = "no_targets"
            else:
                return self.async_create_entry(data=user_input)
        current = {**self.config_entry.options, **(user_input or {})}
        selected = current.get("phones", [])
        targets = sorted(
            set(selected)
            | {
                name
                for name in self.hass.services.async_services_for_domain("notify")
                if name.startswith("mobile_app_")
            }
        )
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "live_activity", default=current.get("live_activity", False)
                    ): BooleanSelector(),
                    vol.Optional("phones", default=selected): SelectSelector(
                        SelectSelectorConfig(options=targets, multiple=True)
                    ),
                    vol.Required(
                        "ready_minutes", default=current.get("ready_minutes", 2)
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=0, max=15, step=1, unit_of_measurement="min"
                        )
                    ),
                }
            ),
        )
