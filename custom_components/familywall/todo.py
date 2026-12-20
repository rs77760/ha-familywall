"""Native Home Assistant to-do and shopping lists."""
from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import FamilyWallError, parse_bool, parse_dt
from .const import CONF_FAMILY_ID


async def async_setup_entry(hass, entry, async_add_entities):
    client, coordinator = entry.runtime_data
    known = set()

    def discover():
        new = [FamilyWallList(client, coordinator, entry.data[CONF_FAMILY_ID], uid) for uid in coordinator.data["lists"] if uid not in known]
        known.update(entity.list_id for entity in new)
        if new:
            async_add_entities(new)

    discover()
    entry.async_on_unload(coordinator.async_add_listener(discover))


class FamilyWallList(CoordinatorEntity, TodoListEntity):
    _attr_supported_features = TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM

    def __init__(self, client, coordinator, family_id, list_id):
        super().__init__(coordinator)
        self.client = client
        self.list_id = list_id
        info = coordinator.data["lists"][list_id]
        self._attr_name = f"FamilyWall – {info['name']}"
        self._attr_unique_id = f"{family_id}_{list_id}"
        self._attr_icon = "mdi:cart-outline" if info.get("taskListType") == "SHOPPING_LIST" else "mdi:clipboard-check-outline"

    @property
    def available(self):
        return super().available and self.list_id in self.coordinator.data["items"]

    @property
    def todo_items(self):
        items = []
        for row in self.coordinator.data["items"].get(self.list_id, []):
            due = None
            if row.get("dueDate") and row["dueDate"] != "$empty":
                try:
                    due = parse_dt(row["dueDate"])
                except FamilyWallError:
                    pass
            items.append(TodoItem(uid=row["metaId"], summary=row["text"], status=TodoItemStatus.COMPLETED if parse_bool(row["complete"]) else TodoItemStatus.NEEDS_ACTION, due=due, description=row.get("description")))
        return items

    async def _change(self, operation):
        try:
            await operation
        except FamilyWallError as err:
            raise HomeAssistantError(str(err)) from err
        finally:
            await self.coordinator.async_request_refresh()

    async def async_create_todo_item(self, item):
        await self._change(self.client.add_item(self.list_id, item.summary))

    async def async_update_todo_item(self, item):
        completed = None if item.status is None else item.status == TodoItemStatus.COMPLETED
        await self._change(self.client.update_item(self.list_id, item.uid, item.summary, completed))

    async def async_delete_todo_items(self, uids):
        await self._change(self.client.delete_items(self.list_id, uids))
