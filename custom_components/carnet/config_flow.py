"""Adding Carnet: paste a token made in Carnet's web app."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CarnetApi, CarnetAuthError, CarnetError
from .const import CONF_KEY, DEFAULT_KEY, DEFAULT_URL, DOMAIN

# Another backend, such as a local one while developing Carnet. Folded away: nobody else needs it.
ADVANCED = "advanced"
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_TOKEN): str,
        vol.Required(ADVANCED): section(
            vol.Schema({vol.Required(CONF_URL, default=DEFAULT_URL): str, vol.Required(CONF_KEY, default=DEFAULT_KEY): str}),
            {"collapsed": True},
        ),
    }
)


class CarnetConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _check(self, token: str, url: str, key: str) -> tuple[str | None, dict[str, str]]:
        """The account the token belongs to, or what went wrong."""
        try:
            state = await CarnetApi(async_get_clientsession(self.hass), url, key, token).state()
        except CarnetAuthError:
            return None, {"base": "invalid_auth"}
        except CarnetError:
            return None, {"base": "cannot_connect"}
        return state["account"], {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            advanced = user_input.get(ADVANCED, {})
            url = advanced.get(CONF_URL, DEFAULT_URL).strip()
            key = advanced.get(CONF_KEY, DEFAULT_KEY).strip()
            account, errors = await self._check(token, url, key)
            if account:
                # One entry per person: a second token of theirs would show the same cars twice.
                await self.async_set_unique_id(account)
                self._abort_if_unique_id_configured()
                data = {CONF_TOKEN: token}
                if url != DEFAULT_URL or key != DEFAULT_KEY:
                    data |= {CONF_URL: url, CONF_KEY: key}
                return self.async_create_entry(title="Carnet", data=data)
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The token was revoked: a new one of the same person replaces it."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            account, errors = await self._check(
                token, entry.data.get(CONF_URL, DEFAULT_URL), entry.data.get(CONF_KEY, DEFAULT_KEY)
            )
            if account:
                await self.async_set_unique_id(account)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: token})
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}), errors=errors
        )
