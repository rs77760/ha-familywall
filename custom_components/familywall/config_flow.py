"""Configure FamilyWall using the account's existing credentials."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers import selector
from .client import AuthenticationError, FamilyWallClient, FamilyWallError
from .const import DOMAIN, CONF_FAMILY_ID, CONF_FAMILY_NAME


class FamilyWallConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._validate(user_input, "reauth_confirm")

    async def async_step_user(self, user_input=None):
        return await self._validate(user_input, "user")

    async def _validate(self, user_input, step_id):
        errors = {}
        if user_input is not None:
            client = FamilyWallClient(user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD])
            try:
                family = await client.discover()
                await client.lists()
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except FamilyWallError:
                errors["base"] = "cannot_connect"
            finally:
                await client.close()
            if not errors:
                if step_id == "reauth_confirm":
                    entry = self._get_reauth_entry()
                    if str(family["family_id"]) != entry.data[CONF_FAMILY_ID]:
                        errors["base"] = "wrong_family"
                    else:
                        return self.async_update_reload_and_abort(entry, data_updates=user_input)
                else:
                    await self.async_set_unique_id(str(family["family_id"]))
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=family.get("name") or "FamilyWall", data={**user_input, CONF_FAMILY_ID: str(family["family_id"]), CONF_FAMILY_NAME: family.get("name") or "FamilyWall"})
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema({vol.Required(CONF_EMAIL): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL)), vol.Required(CONF_PASSWORD): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))}), errors=errors)
