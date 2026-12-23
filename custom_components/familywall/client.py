"""FamilyWall web API client. All writes are explicit and never automatically retried."""
from __future__ import annotations

import asyncio
import re
import uuid
from time import monotonic
from datetime import datetime, timedelta, timezone

import aiohttp

API = "https://api.familywall.com/api"


class FamilyWallError(Exception):
    pass


class AuthenticationError(FamilyWallError):
    pass


class SessionExpired(FamilyWallError):
    pass


def unwrap(payload, endpoint):
    if not isinstance(payload, dict) or not isinstance(payload.get("a00"), dict):
        raise FamilyWallError("Réponse FamilyWall non reconnue")
    result = payload["a00"]
    if "un" in result:
        info = result.get("un") or {}
        info = info.get("un", {}) if isinstance(info, dict) else {}
        if isinstance(info, dict) and (str(info.get("FiZClassId")) == "501" or "NOAUTHENT" in str(info.get("message", ""))):
            raise SessionExpired("Session FamilyWall expirée")
        raise FamilyWallError("Requête refusée par FamilyWall")
    if "ex" in result:
        if endpoint == "log2in":
            raise AuthenticationError("Connexion FamilyWall refusée")
        raise FamilyWallError("Requête refusée par FamilyWall")
    if isinstance(result.get("r"), dict) and "r" in result["r"]:
        return result["r"]["r"]
    raise FamilyWallError("Réponse FamilyWall incomplète")


def extract_array(data, *keys):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in keys:
            if isinstance(data.get(key), list):
                return data[key]
    raise FamilyWallError("Liste FamilyWall non reconnue")


def parse_bool(value):
    if value is True or value == "true":
        return True
    if value is False or value == "false":
        return False
    raise FamilyWallError("État FamilyWall non reconnu")


def parse_dt(value):
    if not isinstance(value, str):
        raise FamilyWallError("Date FamilyWall non reconnue")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as err:
        raise FamilyWallError("Date FamilyWall invalide") from err
    if result.tzinfo is None:
        raise FamilyWallError("Date FamilyWall sans fuseau horaire")
    return result


def parse_events(data):
    events = {}
    for row in extract_array(data, "events", "datas", "updatedCreated", "results"):
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ("eventId", "text", "startDate", "endDate")):
            raise FamilyWallError("Événement FamilyWall incomplet")
        start, end = parse_dt(row["startDate"]), parse_dt(row["endDate"])
        if parse_bool(row.get("allDay")):
            start, end = start.date(), end.date() + timedelta(days=1)
        if end <= start:
            raise FamilyWallError("Durée d’événement FamilyWall invalide")
        events[row["eventId"]] = (start, end, row)
    return events


class FamilyWallClient:
    def __init__(self, username, password):
        self.username = username
        self._password = password
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25))
        self._authorization = None
        self.lock = asyncio.Lock()
        self.family = None
        self._event_cache = None

    async def close(self):
        await self._session.close()

    async def _request(self, endpoint, fields):
        headers = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        if self._authorization:
            headers["Authorization"] = self._authorization
        try:
            async with self._session.post(f"{API}/{endpoint}", data={"partnerScope": "Family", **fields}, headers=headers, allow_redirects=False) as response:
                if response.status in (401, 403):
                    raise SessionExpired("Session FamilyWall expirée")
                if response.status != 200:
                    raise FamilyWallError(f"FamilyWall inaccessible (HTTP {response.status})")
                try:
                    payload = await response.json(content_type=None)
                except ValueError as err:
                    raise FamilyWallError("Réponse FamilyWall non valide") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FamilyWallError("Connexion à FamilyWall impossible") from err
        return unwrap(payload, endpoint)

    async def _login(self):
        self._authorization = None
        self._session.cookie_jar.clear()
        try:
            async with self._session.get("https://www.familywall.com/config/fiz_config.js", allow_redirects=False) as response:
                response.raise_for_status()
                config = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FamilyWallError("Configuration web FamilyWall inaccessible") from err
        match = re.search(r'BASIC_AUTHORIZATION:\s*"(Basic [A-Za-z0-9+/=]+)"', config)
        if not match:
            raise FamilyWallError("Configuration web FamilyWall non reconnue")
        self._authorization = match.group(1)
        try:
            payload = await self._request("log2generateaccesstokenbypassword", {"transactional": "true", "a00identifier": self.username, "a00password": self._password, "a00tokentype": "Bearer", "a00deviceId": "homeassistant-" + uuid.uuid5(uuid.NAMESPACE_URL, self.username).hex})
        finally:
            self._authorization = None
        if not isinstance(payload, dict) or not payload.get("access_token") or str(payload.get("token_type", "")).lower() != "bearer":
            raise FamilyWallError("FamilyWall : jeton Bearer absent")
        self._authorization = "Bearer " + payload["access_token"]

    async def _call(self, endpoint, fields, *, write=False):
        if not self._authorization:
            await self._login()
        try:
            return await self._request(endpoint, fields)
        except SessionExpired:
            self._authorization = None
            if write:
                raise FamilyWallError("Session expirée pendant la modification ; vérifiez FamilyWall avant de réessayer") from None
            await self._login()
            return await self._request(endpoint, fields)

    async def discover(self):
        async with self.lock:
            data = await self._call("accgetallfamily", {"a01call": "prfgetProfiles"})
            if isinstance(data, list) and len(data) == 1:
                data = data[0]
            if not isinstance(data, dict) or not data.get("family_id") or not isinstance(data.get("members"), list):
                raise FamilyWallError("Impossible d’identifier une famille unique")
            if self.family and str(data["family_id"]) != str(self.family["family_id"]):
                raise AuthenticationError("Le compte FamilyWall a changé de famille")
            self.family = data
            return data

    async def lists(self):
        async with self.lock:
            data = await self._call("taskgettasklists", {})
            rows = extract_array(data, "lists", "taskLists", "results")
            if any(not isinstance(row, dict) or not isinstance(row.get("metaId"), str) or not row["metaId"].startswith("taskList/") or not row.get("name") for row in rows):
                raise FamilyWallError("Liste FamilyWall incomplète")
            return {row["metaId"]: row for row in rows}

    async def _items_locked(self, list_id):
        data = await self._call("tasklist", {"a00listId": list_id})
        rows = extract_array(data, "items", "tasks", "listItems")
        if any(not isinstance(row, dict) or not isinstance(row.get("metaId"), str) or not row["metaId"].startswith("task/") or row.get("taskListId") != list_id or not isinstance(row.get("text"), str) for row in rows):
            raise FamilyWallError("Contenu de liste FamilyWall inattendu")
        for row in rows:
            parse_bool(row.get("complete"))
        return rows

    async def items(self, list_id):
        async with self.lock:
            return await self._items_locked(list_id)

    async def events(self, start, end):
        async with self.lock:
            key = (start.isoformat(), end.isoformat())
            cached = self._event_cache
            if cached and cached[0] == key and monotonic() - cached[1] < 30:
                return cached[2]
            result = await self._events_locked(start, end)
            self._event_cache = (key, monotonic(), result)
            return result

    async def _events_locked(self, start, end):
        result = {}
        while start < end:
            stop = min(start + timedelta(days=30), end)
            data = await self._call("evtlistinterval", {"calendarId": f"calendar/{self.family['family_id']}", "a00from": start.isoformat(), "a00to": stop.isoformat()})
            result.update(parse_events(data))
            start = stop
        return result

    async def mutate_event(self, action, uid, fields, attendee_names, old_start, old_end, new_start, new_end):
        async with self.lock:
            members = self.family['members']
            by_name = {row.get('firstName') or row.get('name'): row['accountId'] for row in members if row.get('accountId')}
            if len(by_name) != len(members) or any(name not in by_name for name in attendee_names):
                raise FamilyWallError('Participants inconnus ou ambigus')
            ids = [by_name[name] for name in attendee_names] if attendee_names else list(by_name.values())
            to_all = not attendee_names
            if action != 'create':
                before = (await self._events_locked(old_start, old_end)).get(uid)
                if not before:
                    raise FamilyWallError('Rendez-vous introuvable ; actualisez l’agenda')
                row = before[2]
                if row.get('recurrency') not in (None, '', 'NONE') or row.get('rrule') or row.get('editable') in (False, 'false') or row.get('eventMasterId', uid) != uid:
                    raise FamilyWallError('Ce rendez-vous récurrent ou en lecture seule doit être modifié dans FamilyWall')
            self._event_cache = None
            if action == 'delete':
                await self._call('evtdelete', {'option': 'All', 'eventId': uid}, write=True)
                if uid in await self._events_locked(old_start, old_end):
                    raise FamilyWallError('Suppression non confirmée dans FamilyWall')
                return uid
            attendee_fields = {'isToAll': str(to_all).lower(), **{f'attendee.{i}.accountId': value for i, value in enumerate(ids)}}
            if action == 'create':
                response = await self._call('evtcreate', {**fields, **attendee_fields, 'recurrency': 'NONE', 'recurrencyInterval': '1'}, write=True)
                uid = response.get('eventId') if isinstance(response, dict) else None
            else:
                await self._call('evtupdate', {'option': 'All', 'calendarId': f"calendar/{self.family['family_id']}", 'metaId': uid, **fields, **attendee_fields}, write=True)
            after = (await self._events_locked(new_start, new_end)).get(uid)
            if not after:
                raise FamilyWallError('Enregistrement non retrouvé dans FamilyWall ; actualisez avant de réessayer')
            begin, finish, row = after
            expected_begin, expected_finish = parse_dt(fields['startDate']), parse_dt(fields['endDate'])
            if fields['allDay'] == 'true':
                expected_begin, expected_finish = expected_begin.date(), expected_finish.date() + timedelta(days=1)
            if (begin != expected_begin or finish != expected_finish or row.get('text') != fields['text'] or (row.get('where') or '') != fields['where'] or (row.get('description') or '') != fields['description'] or (row.get('toAll') in (True, 'true')) != to_all or (not to_all and set(map(str, row.get('attendeeIds') or [])) != set(map(str, ids)))):
                raise FamilyWallError('FamilyWall a enregistré des valeurs différentes ; actualisez avant de réessayer')
            return uid

    async def add_item(self, list_id, text):
        if not text or not text.strip():
            raise FamilyWallError("Le texte est obligatoire")
        async with self.lock:
            await self._items_locked(list_id)
            result = await self._call("taskcreate2", {"taskListId": list_id, "text": text, "assignee": "$empty", "taskCategoryId": "", "dueDate": "$empty", "picture": "$empty"}, write=True)
            uid = result.get("metaId", result.get("taskId")) if isinstance(result, dict) else None
            if not uid or not any(row["metaId"] == uid and row["text"] == text for row in await self._items_locked(list_id)):
                raise FamilyWallError("Ajout non confirmé ; vérifiez la liste avant de réessayer")

    async def update_item(self, list_id, uid, summary, completed):
        async with self.lock:
            before = next((row for row in await self._items_locked(list_id) if row["metaId"] == uid), None)
            if before is None:
                raise FamilyWallError("Élément introuvable dans cette liste")
            if summary is not None and summary != before["text"]:
                if not summary.strip():
                    raise FamilyWallError("Le texte est obligatoire")
                await self._call("taskupdate2", {"taskId": uid, "text": summary}, write=True)
            if completed is not None and completed != parse_bool(before["complete"]):
                await self._call("taskmark", {"a00taskId": uid, "a00complete": str(completed).lower()}, write=True)
            after = next((row for row in await self._items_locked(list_id) if row["metaId"] == uid), None)
            if after is None or (summary is not None and after["text"] != summary) or (completed is not None and parse_bool(after["complete"]) != completed):
                raise FamilyWallError("Modification non confirmée")

    async def delete_items(self, list_id, uids):
        async with self.lock:
            existing = {row["metaId"] for row in await self._items_locked(list_id)}
            if not set(uids) <= existing:
                raise FamilyWallError("Un élément est introuvable dans cette liste")
            for uid in dict.fromkeys(uids):
                await self._call("taskdelete", {"a00taskId": uid}, write=True)
            if set(uids) & {row["metaId"] for row in await self._items_locked(list_id)}:
                raise FamilyWallError("Suppression non confirmée")

    async def create_event(self, fields):
        async with self.lock:
            members = self.family["members"]
            ids = [row["accountId"] for row in members if isinstance(row, dict) and row.get("accountId")]
            if not ids:
                raise FamilyWallError("Membres FamilyWall indisponibles")
            result = await self._call("evtcreate", {**fields, "isToAll": "true", **{f"attendee.{i}.accountId": val for i, val in enumerate(ids)}}, write=True)
            self._event_cache = None
            if not isinstance(result, dict) or not (result.get("eventId") or result.get("metaId")):
                raise FamilyWallError("Création non confirmée ; vérifiez FamilyWall avant de réessayer")