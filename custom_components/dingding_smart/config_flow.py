"""Config and options flow."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .api import DingdingApi, DingdingApiError, DingdingAuthError
from .const import (
    CONF_DOORBELL_SECONDS,
    CONF_EMAIL,
    CONF_NIGHT_END,
    CONF_NIGHT_INTERVAL,
    CONF_NIGHT_START,
    CONF_POLL_INTERVAL,
    CONF_PASSWORD,
    CONF_REGION,
    DEFAULT_NIGHT_END,
    DEFAULT_NIGHT_INTERVAL,
    DEFAULT_NIGHT_START,
    DEFAULT_POLL_INTERVAL,
    DOORBELL_ON_SECONDS,
    DOMAIN,
    REGION_CHN,
    REGION_DATA,
)

_LOGGER = logging.getLogger(__name__)


class DingdingConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the account the phone app uses."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            region = user_input[CONF_REGION]
            await self.async_set_unique_id(f"{region}:{email.lower()}")
            self._abort_if_unique_id_configured()

            api = DingdingApi(
                async_get_clientsession(self.hass),
                region,
                email,
                user_input[CONF_PASSWORD],
            )
            try:
                await api.async_login()
                devices = await api.async_get_devices()
            except DingdingAuthError:
                errors["base"] = "invalid_auth"
            except DingdingApiError as err:
                _LOGGER.warning("connection test failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                if not devices:
                    errors["base"] = "no_devices"
                else:
                    return self.async_create_entry(
                        title=f"叮叮智能 ({email})",
                        data={
                            CONF_REGION: region,
                            CONF_EMAIL: email,
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REGION, default=REGION_CHN): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                {"value": key, "label": value["label"]}
                                for key, value in REGION_DATA.items()
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required(CONF_EMAIL): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.EMAIL)
                    ),
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Entry hit an auth error; ask for the password again."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="reauth_failed")

        errors: dict[str, str] = {}
        if user_input is not None:
            api = DingdingApi(
                async_get_clientsession(self.hass),
                entry.data.get(CONF_REGION, REGION_CHN),
                entry.data[CONF_EMAIL],
                user_input[CONF_PASSWORD],
            )
            try:
                await api.async_login()
            except DingdingAuthError:
                errors["base"] = "invalid_auth"
            except DingdingApiError as err:
                _LOGGER.warning("reauth connection failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]},
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"email": str(entry.data.get(CONF_EMAIL, ""))},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DingdingOptionsFlow()


class DingdingOptionsFlow(OptionsFlow):
    """Doorbell pulse length."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DOORBELL_SECONDS,
                        default=self.config_entry.options.get(
                            CONF_DOORBELL_SECONDS, DOORBELL_ON_SECONDS
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=1, max=600, step=1, mode=NumberSelectorMode.BOX
                        )
                    ),
                    vol.Required(
                        CONF_POLL_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=1, max=600, step=1, mode=NumberSelectorMode.BOX
                        )
                    ),
                    vol.Required(
                        CONF_NIGHT_START,
                        default=self.config_entry.options.get(
                            CONF_NIGHT_START, DEFAULT_NIGHT_START
                        ),
                    ): TimeSelector(),
                    vol.Required(
                        CONF_NIGHT_END,
                        default=self.config_entry.options.get(
                            CONF_NIGHT_END, DEFAULT_NIGHT_END
                        ),
                    ): TimeSelector(),
                    vol.Required(
                        CONF_NIGHT_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_NIGHT_INTERVAL, DEFAULT_NIGHT_INTERVAL
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=1, max=600, step=1, mode=NumberSelectorMode.BOX
                        )
                    ),
                }
            ),
        )
