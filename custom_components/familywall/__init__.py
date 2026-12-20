"""FamilyWall calendar and shopping/task lists."""
from datetime import datetime, timedelta, timezone
import logging
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import AuthenticationError, FamilyWallClient, FamilyWallError
from .const import CONF_FAMILY_ID, PLATFORMS

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry):
    client = FamilyWallClient(entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
    try:
        family = await client.discover()
        if str(family["family_id"]) != entry.data[CONF_FAMILY_ID]:
            raise AuthenticationError("Famille différente")
    except AuthenticationError as err:
        await client.close()
        raise ConfigEntryAuthFailed("Connexion FamilyWall refusée") from err
    except FamilyWallError as err:
        await client.close()
        raise ConfigEntryNotReady("FamilyWall indisponible") from err

    async def refresh():
        try:
            lists = await client.lists()
            items = {list_id: await client.items(list_id) for list_id in lists}
            now = dt_util.now()
            events = await client.events(now - timedelta(days=1), now + timedelta(days=30))
            return {"lists": lists, "items": items, "events": events}
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed("Connexion FamilyWall refusée") from err
        except FamilyWallError as err:
            raise UpdateFailed(str(err)) from err

    coordinator = DataUpdateCoordinator(hass, _LOGGER, name="FamilyWall", update_interval=timedelta(minutes=5), update_method=refresh)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = (client, coordinator)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        async def change_event(call):
            data = call.data
            action = data.get('action')
            if action not in ('create', 'update', 'delete'):
                raise HomeAssistantError('Action inconnue')
            def stamp(key):
                value = datetime.fromisoformat(data[key].replace('Z', '+00:00'))
                if value.tzinfo is None:
                    raise ValueError('Fuseau horaire obligatoire')
                return value
            try:
                old_start, old_end = stamp('old_start'), stamp('old_end')
                new_start, new_end = stamp('new_start'), stamp('new_end')
                fields = {}
                if action != 'delete':
                    if not data.get('summary', '').strip() or new_start >= new_end:
                        raise ValueError('Titre ou dates invalides')
                    all_day = data.get('all_day', False)
                    fields = {'text': data['summary'].strip(), 'where': data.get('location', ''), 'description': data.get('description', ''), 'allDay': str(all_day).lower()}
                    if all_day:
                        fields.update(startDate=new_start.date().isoformat()+'T00:00:00.000Z', endDate=(new_end.date()-timedelta(days=1)).isoformat()+'T23:59:59.000Z')
                    else:
                        fields.update(startDate=new_start.astimezone(timezone.utc).isoformat(), endDate=new_end.astimezone(timezone.utc).isoformat(), timeZone=hass.config.time_zone)
                uid = await client.mutate_event(action, data.get('uid'), fields, data.get('attendees', []), old_start-timedelta(days=1), old_end+timedelta(days=1), new_start-timedelta(days=1), new_end+timedelta(days=1))
                await coordinator.async_request_refresh()
                return {'confirmed': True, 'uid': uid}
            except (KeyError, ValueError, TypeError, FamilyWallError) as err:
                raise HomeAssistantError(str(err)) from err
        hass.services.async_register('familywall', 'change_event', change_event, supports_response=SupportsResponse.ONLY)
    except BaseException:
        await client.close()
        raise
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data[0].close()
    hass.services.async_remove('familywall', 'change_event')
    return True
