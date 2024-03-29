import asyncio
from types import SimpleNamespace

import pytest
from telethon import errors, types

from forwarder.engine import MAX_ATTEMPTS, Forwarder

A, B, C = -1001, -1002, -1003


class FakeClient:
    def __init__(self, problems=None):
        self.problems = problems or {}
        self.sent, self.forwarded, self.handler = [], [], None

    def add_event_handler(self, callback, event):
        self.handler = callback

    def remove_event_handler(self, callback):
        self.handler = None

    async def send_message(self, chat_id, message):
        await self._send(self.sent, chat_id, message)

    async def forward_messages(self, chat_id, message):
        await self._send(self.forwarded, chat_id, message)

    async def _send(self, log, chat_id, message):
        if self.problems.get(chat_id):
            raise self.problems[chat_id].pop(0)
        log.append((chat_id, getattr(message, "id", message)))


def make(problems=None):
    client, status, naps = FakeClient(problems), [], []

    async def sleep(seconds):
        naps.append(seconds)
        await asyncio.sleep(0)

    return client, Forwarder(client, status.append, {B: "Bee"}, sleep=sleep), status, naps


async def receive(client, id, chat=A, fwd_from=None):
    await client.handler(SimpleNamespace(
        chat_id=chat, message=SimpleNamespace(id=id, fwd_from=fwd_from)))


async def settle():
    for _ in range(100):
        await asyncio.sleep(0)


def flood(seconds):
    return errors.FloodWaitError(request=None, capture=seconds)


async def test_messages_reach_every_destination_in_order():
    client, engine, status, naps = make()
    engine.start([A], [B, C])
    await receive(client, 1)
    await receive(client, 2)
    await settle()
    assert client.sent == [(B, 1), (C, 1), (B, 2), (C, 2)]
    assert (engine.sent, engine.failed) == (4, 0)
    assert naps == [1.0] * 4
    assert status[0] == "Sent to Bee"
    await engine.stop()


@pytest.mark.parametrize("sources, destinations", [([A, B], [B]), ([], [B]), ([A], [])])
async def test_unsafe_or_empty_selection_never_starts(sources, destinations):
    client, engine, *_ = make()
    with pytest.raises(ValueError):
        engine.start(sources, destinations)
    assert not engine.running and client.handler is None


async def test_only_one_worker_can_run():
    _, engine, *_ = make()
    engine.start([A], [B])
    with pytest.raises(ValueError):
        engine.start([A], [C])
    await engine.stop()


async def test_same_message_is_sent_once():
    client, engine, *_ = make()
    engine.start([A], [B])
    await receive(client, 1)
    await receive(client, 1)
    await settle()
    assert client.sent == [(B, 1)]
    await engine.stop()


async def test_posts_copied_back_from_a_destination_are_ignored():
    client, engine, *_ = make()
    destination = -1000000000077
    engine.start([A], [destination])
    copied = types.MessageFwdHeader(date=None, from_id=types.PeerChannel(77))
    await receive(client, 1, fwd_from=copied)
    await settle()
    assert client.sent == []
    await engine.stop()


async def test_one_bad_destination_does_not_stop_the_others():
    client, engine, status, _ = make({B: [errors.ChatWriteForbiddenError(None)]})
    engine.start([A], [B, C])
    await receive(client, 1)
    await settle()
    assert client.sent == [(C, 1)]
    assert (engine.sent, engine.failed) == (1, 1)
    assert status[0] == "Bee: You aren't allowed to post in this chat."
    await engine.stop()


async def test_flood_wait_is_waited_out_and_retried():
    client, engine, _, naps = make({B: [flood(90)]})
    engine.start([A], [B])
    await receive(client, 1)
    await settle()
    assert client.sent == [(B, 1)]
    assert naps == [91, 1.0]
    await engine.stop()


async def test_gives_up_after_repeated_flood_waits():
    client, engine, status, _ = make({B: [flood(5) for _ in range(MAX_ATTEMPTS)]})
    engine.start([A], [B])
    await receive(client, 1)
    await settle()
    assert client.sent == [] and engine.failed == 1
    assert "skipped" in status[-1]
    await engine.stop()


async def test_slow_mode_does_not_hold_up_other_chats():
    slow = errors.SlowModeWaitError(request=None, capture=300)
    client, engine, _, naps = make({B: [slow]})
    engine.start([A], [B, C])
    await receive(client, 1)
    await settle()
    assert client.sent == [(C, 1)] and naps == [1.0]
    await engine.stop()


async def test_real_forward_keeps_the_author():
    client, engine, *_ = make()
    engine.start([A], [B], keep_author=True)
    await receive(client, 1)
    await settle()
    assert client.forwarded == [(B, 1)] and client.sent == []
    await engine.stop()


async def test_stop_ends_the_worker_and_allows_a_restart():
    client, engine, *_ = make()
    engine.start([A], [B])
    await engine.stop()
    assert client.handler is None and not engine.running
    engine.start([A], [B])
    await receive(client, 5)
    await settle()
    assert client.sent == [(B, 5)]
    await engine.stop()


async def test_custom_message_reports_failures():
    client, engine, *_ = make({B: [ConnectionError()]})
    failures = await engine.broadcast("Hello", [B, C])
    assert client.sent == [(C, "Hello")]
    assert failures == {B: "Couldn't reach Telegram. Check your internet connection."}


@pytest.mark.parametrize("text, destinations", [("  ", [B]), ("Hello", [])])
async def test_empty_custom_message_is_refused(text, destinations):
    _, engine, *_ = make()
    with pytest.raises(ValueError):
        await engine.broadcast(text, destinations)
