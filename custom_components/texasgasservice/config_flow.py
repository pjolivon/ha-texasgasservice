"""Config flow for Texas Gas Service."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    TexasGasServiceAuthError,
    TexasGasServiceClient,
    TexasGasServiceError,
    _normalize_account_number,
)
from .const import CONF_BILLING_ACCOUNT_NUMBER, CONF_TOKEN, DOMAIN, PORTAL_ROOT_URL

_LOGGER = logging.getLogger(__name__)

# Plain-text, single-line steps rendered as inline form rows, right above the
# submit button. HA's ConstantSelector shows its "label" as raw text with no
# markdown support (confirmed from the frontend source), so each step is its
# own short field rather than one multi-line/markdown block.
_TOKEN_STEPS = [
    "1. Open texasgasservice.com/login in your browser and log in.",
    "2. Open Developer Tools (press F12, or right-click the page → Inspect).",
    "3. Go to the Application tab (Chrome/Edge) or Storage tab (Firefox).",
    "4. Expand Cookies in the sidebar and select www.texasgasservice.com.",
    "5. Find the cookie named \"ogtoken\" and copy its Value.",
    "6. Paste that value into Session Token above, then submit.",
]

# Markdown link to the portal login page, passed to the config-flow step
# descriptions as the {login_link} placeholder — hassfest rejects raw URLs
# in translation strings.
_LOGIN_LINK = f"[texasgasservice.com/login]({PORTAL_ROOT_URL}login)"

_MAX_ERROR_DETAIL_LEN = 300


def _steps_schema_dict() -> dict:
    return {
        vol.Optional(f"step_{i}", default=True): selector.ConstantSelector({"value": True, "label": text})
        for i, text in enumerate(_TOKEN_STEPS, start=1)
    }


STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BILLING_ACCOUNT_NUMBER): str,
        vol.Required(CONF_TOKEN): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
        **_steps_schema_dict(),
    }
)

STEP_REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_TOKEN): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
        **_steps_schema_dict(),
    }
)


async def _validate(hass, billing_account_number: str, token: str) -> None:
    client = TexasGasServiceClient(async_get_clientsession(hass), token)
    await client.async_get_account_summary(billing_account_number)


def _error_detail(err: Exception) -> str:
    text = str(err)
    return text if len(text) <= _MAX_ERROR_DETAIL_LEN else text[:_MAX_ERROR_DETAIL_LEN] + "…"


class TexasGasServiceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Texas Gas Service."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        # The step description references {login_link}; always supply it.
        description_placeholders: dict[str, str] = {"login_link": _LOGIN_LINK}

        if user_input is not None:
            await self.async_set_unique_id(_normalize_account_number(user_input[CONF_BILLING_ACCOUNT_NUMBER]))
            self._abort_if_unique_id_configured()

            try:
                await _validate(self.hass, user_input[CONF_BILLING_ACCOUNT_NUMBER], user_input[CONF_TOKEN])
            except TexasGasServiceAuthError as err:
                _LOGGER.warning("Texas Gas Service auth check failed during setup: %s", err)
                errors["base"] = "auth"
                description_placeholders["error"] = _error_detail(err)
            except TexasGasServiceError as err:
                _LOGGER.warning("Texas Gas Service connection check failed during setup: %s", err)
                errors["base"] = "cannot_connect"
                description_placeholders["error"] = _error_detail(err)
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating Texas Gas Service token")
                errors["base"] = "unknown"
                description_placeholders["error"] = _error_detail(err)
            else:
                return self.async_create_entry(
                    title=f"Texas Gas Service ({user_input[CONF_BILLING_ACCOUNT_NUMBER]})",
                    data={
                        CONF_BILLING_ACCOUNT_NUMBER: user_input[CONF_BILLING_ACCOUNT_NUMBER],
                        CONF_TOKEN: user_input[CONF_TOKEN],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
            description_placeholders=description_placeholders,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        # The step description references {login_link}; always supply it.
        description_placeholders: dict[str, str] = {"login_link": _LOGIN_LINK}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            try:
                await _validate(
                    self.hass, reauth_entry.data[CONF_BILLING_ACCOUNT_NUMBER], user_input[CONF_TOKEN]
                )
            except TexasGasServiceAuthError as err:
                _LOGGER.warning("Texas Gas Service auth check failed during reauth: %s", err)
                errors["base"] = "auth"
                description_placeholders["error"] = _error_detail(err)
            except TexasGasServiceError as err:
                _LOGGER.warning("Texas Gas Service connection check failed during reauth: %s", err)
                errors["base"] = "cannot_connect"
                description_placeholders["error"] = _error_detail(err)
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating Texas Gas Service token")
                errors["base"] = "unknown"
                description_placeholders["error"] = _error_detail(err)
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data={**reauth_entry.data, CONF_TOKEN: user_input[CONF_TOKEN]},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_SCHEMA,
            errors=errors,
            description_placeholders=description_placeholders,
        )
