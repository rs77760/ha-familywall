"""Native Home Assistant calendar backed by FamilyWall."""
from datetime import datetime, time, timedelta, timezone
import re

from homeassistant.components.calendar import CalendarEntity, CalendarEntityFeature, CalendarEvent
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .client import FamilyWallError
from .const import CONF_FAMILY_ID


async def async_setup_entry(hass, entry, async_add_entities):
    client, coordinator = entry.runtime_data
    family_id = entry.data[CONF_FAMILY_ID]
    members = {str(row['accountId']): row for row in client.family['members'] if row.get('accountId')}
    async_add_entities([FamilyWallCalendar(client, coordinator, family_id),
                        AssignedCalendar(client, coordinator, family_id, members),
                        *(AssignedCalendar(client, coordinator, family_id, members, member_id) for member_id in members)])


def member_color(value):
    if isinstance(value, str):
        value = value.strip().removeprefix('#').removeprefix('0x')
        if re.fullmatch(r'[0-9a-fA-F]{6}', value):
            return '#' + value.lower()
        if re.fullmatch(r'[0-9a-fA-F]{8}', value):
            return '#' + value[-6:].lower()
    return None


def member_name(row):
    return row.get('firstName') or row.get('name') or 'Membre'


def as_datetime(value):
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min, tzinfo=dt_util.DEFAULT_TIME_ZONE)


def calendar_events(events, start, end):
    found = []
    for uid, (begin, finish, row) in events.items():
        if as_datetime(finish) <= start or as_datetime(begin) >= end:
            continue
        found.append(CalendarEvent(start=begin, end=finish, summary=row["text"], description=row.get("description"), location=row.get("where"), uid=uid))
    return sorted(found, key=lambda event: as_datetime(event.start))


class FamilyWallCalendar(CoordinatorEntity, CalendarEntity):
    _attr_name = "FamilyWall – Calendrier familial"
    _attr_icon = "mdi:calendar-heart"
    _attr_supported_features = CalendarEntityFeature.CREATE_EVENT

    def __init__(self, client, coordinator, family_id):
        super().__init__(coordinator)
        self.client = client
        self._attr_unique_id = f"{family_id}_calendar"

    @property
    def event(self):
        now = dt_util.now()
        events = calendar_events(self.filter_events(self.coordinator.data["events"]), now, now + timedelta(days=30))
        return events[0] if events else None

    async def async_get_events(self, hass, start_date, end_date):
        try:
            events = await self.client.events(start_date, end_date)
        except FamilyWallError as err:
            raise HomeAssistantError(str(err)) from err
        return calendar_events(self.filter_events(events), start_date, end_date)

    def filter_events(self, events):
        return events

    async def async_create_event(self, **kwargs):
        start, end = kwargs.get("dtstart"), kwargs.get("dtend")
        if not start or not end or end <= start or kwargs.get("rrule"):
            raise HomeAssistantError("Veuillez choisir un événement simple avec une heure de fin valide")
        if isinstance(start, datetime) != isinstance(end, datetime):
            raise HomeAssistantError("Les dates de début et de fin ne correspondent pas")
        fields = {"text": kwargs.get("summary", ""), "where": kwargs.get("location") or "", "description": kwargs.get("description") or "", "picture": "$empty", "private": "", "recurrency": "NONE", "recurrencyInterval": "1", "byDay": "", "byMonthDay": "", "recurrencyEndDate": "$empty"}
        if not fields["text"].strip():
            raise HomeAssistantError("Le titre est obligatoire")
        if isinstance(start, datetime):
            if start.tzinfo is None or end.tzinfo is None:
                raise HomeAssistantError("Le fuseau horaire est obligatoire")
            fields.update(startDate=start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), endDate=end.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), timeZone=self.hass.config.time_zone, allDay="false")
        else:
            fields.update(startDate=f"{start.isoformat()}T00:00:00.000Z", endDate=f"{(end - timedelta(days=1)).isoformat()}T23:59:59.000Z", allDay="true")
        try:
            await self.client.create_event(fields)
        except FamilyWallError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()
        self.async_update_event_listeners()


class AssignedCalendar(FamilyWallCalendar):
    def __init__(self, client, coordinator, family_id, members, member_id=None):
        super().__init__(client, coordinator, family_id)
        self.members = members
        self.member_id = member_id
        self._attr_unique_id = f'{family_id}_calendar_shared' if member_id is None else f'{family_id}_calendar_member_{member_id}'
        name = 'Toute la famille' if member_id is None else member_name(members[member_id])
        self._attr_name = f'FamilyWall – {name}'
        self._attr_extra_state_attributes = {'familywall_member': name, 'familywall_color': '#78909c' if member_id is None else member_color(members[member_id].get('color'))}
        if member_id is not None:
            self._attr_supported_features = CalendarEntityFeature(0)

    def filter_events(self, events):
        result = {}
        for uid, (begin, finish, row) in events.items():
            ids = {str(value) for value in (row.get('attendeeIds') or [])}
            assigned = ids.intersection(self.members)
            shared = row.get('toAll') in (True, 'true') or not assigned
            if (self.member_id is None and shared) or (not shared and self.member_id in assigned):
                result[uid] = (begin, finish, row)
        return result
