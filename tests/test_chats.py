from types import SimpleNamespace

import pytest
from telethon import types, utils

from forwarder.chats import can_post, load_chats

ADMIN = types.ChatAdminRights(post_messages=True)
MUTED = types.ChatBannedRights(until_date=None, send_messages=True)


def group(id=5, **extra):
    return types.Chat(id=id, title="Group", photo=None, participants_count=2, date=None,
                      version=1, **extra)


def channel(id=5, **extra):
    return types.Channel(id=id, title="Channel", photo=None, date=None, **extra)


@pytest.mark.parametrize("entity, expected", [
    (group(), True),
    (group(default_banned_rights=MUTED), False),
    (group(default_banned_rights=MUTED, admin_rights=types.ChatAdminRights()), True),
    (channel(megagroup=True), True),
    (channel(megagroup=True, banned_rights=MUTED), False),
    (channel(megagroup=True, default_banned_rights=MUTED), False),
    (channel(megagroup=True, gigagroup=True), False),
    (channel(broadcast=True), False),
    (channel(broadcast=True, admin_rights=types.ChatAdminRights()), False),
    (channel(broadcast=True, admin_rights=ADMIN), True),
    (channel(broadcast=True, creator=True), True),
])
def test_can_post(entity, expected):
    assert can_post(entity) is expected


async def test_load_chats_uses_real_ids_and_skips_chats_you_left():
    entities = [
        channel(id=7, megagroup=True), group(id=7), group(id=8, left=True),
        group(id=9, deactivated=True), channel(id=10, left=True), types.User(id=11),
        types.ChatForbidden(id=12, title="Kicked"),
    ]

    class Client:
        async def iter_dialogs(self):
            for entity in entities:
                yield SimpleNamespace(entity=entity, id=utils.get_peer_id(entity),
                                      name=getattr(entity, "title", "Someone"))

    chats = await load_chats(Client())
    assert [chat.id for chat in chats] == [-1000000000007, -7]


async def test_load_chats_is_not_cut_off_at_200():
    class Client:
        async def iter_dialogs(self):
            for number in range(1, 451):
                entity = group(id=number)
                yield SimpleNamespace(entity=entity, id=-number, name=f"Group {number}")

    assert len(await load_chats(Client())) == 450
