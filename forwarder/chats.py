"""Reads the user's groups and channels."""

from dataclasses import dataclass

from telethon import types


@dataclass(frozen=True)
class Chat:
    id: int
    title: str
    can_post: bool


def is_member(entity) -> bool:
    if isinstance(entity, types.Chat):
        return not (entity.left or entity.deactivated or entity.migrated_to)
    return isinstance(entity, types.Channel) and not entity.left


def can_post(entity) -> bool:
    if entity.creator:
        return True
    admin = entity.admin_rights
    if isinstance(entity, types.Channel):
        if entity.broadcast:
            return bool(admin and admin.post_messages)
        if admin:
            return True
        if entity.gigagroup or (entity.banned_rights and entity.banned_rights.send_messages):
            return False
    elif admin:
        return True
    limits = entity.default_banned_rights
    return not (limits and limits.send_messages)


async def load_chats(client) -> list[Chat]:
    chats = []
    async for dialog in client.iter_dialogs():
        if is_member(dialog.entity):
            # dialog.id already has the right prefix for groups and channels.
            chats.append(Chat(dialog.id, dialog.name or "Untitled", can_post(dialog.entity)))
    return sorted(chats, key=lambda chat: chat.title.casefold())
