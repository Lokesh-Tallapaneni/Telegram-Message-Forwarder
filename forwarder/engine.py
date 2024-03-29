"""Forwards new messages and sends custom ones."""

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Callable
from functools import partial

from telethon import errors, events, utils

from .problems import describe

logger = logging.getLogger(__name__)

SEND_DELAY = 1.0  # seconds between two sends, to stay clear of spam limits
MAX_ATTEMPTS = 3
REMEMBERED_MESSAGES = 5000


def check_selection(sources, destinations) -> None:
    if not sources:
        raise ValueError("Pick at least one chat to forward from.")
    if not destinations:
        raise ValueError("Pick at least one chat to forward to.")
    if set(sources) & set(destinations):
        raise ValueError(
            "The same chat is picked on both sides. That would forward messages in a loop."
        )


class Forwarder:
    """Owns every send, so there is only ever one worker talking to Telegram."""

    def __init__(self, client, on_status: Callable[[str], None], names=None,
                 delay: float = SEND_DELAY, sleep=asyncio.sleep):
        self.client = client
        self.on_status = on_status
        self.names = names or {}
        self.delay = delay
        self.sleep = sleep
        self.sent = 0
        self.failed = 0
        self._sending = asyncio.Lock()
        self._seen: OrderedDict[tuple[int, int], None] = OrderedDict()
        self._queue: asyncio.Queue = asyncio.Queue()
        self._worker: asyncio.Task | None = None
        self._destinations: list[int] = []
        self._keep_author = False

    @property
    def running(self) -> bool:
        return self._worker is not None

    def start(self, sources, destinations, keep_author: bool = False) -> None:
        if self.running:
            raise ValueError("Forwarding is already running.")
        check_selection(sources, destinations)
        self.sent = self.failed = 0
        self._destinations = list(destinations)
        self._keep_author = keep_author
        self._queue = asyncio.Queue()
        self.client.add_event_handler(self._on_message, events.NewMessage(chats=list(sources)))
        self._worker = asyncio.create_task(self._work())

    async def stop(self) -> None:
        if not self.running:
            return
        self.client.remove_event_handler(self._on_message)
        worker, self._worker = self._worker, None
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)

    async def broadcast(self, text: str, destinations) -> dict[int, str]:
        """Send one message to every chat and return the ones that failed."""
        if not text.strip():
            raise ValueError("Write a message first.")
        if not destinations:
            raise ValueError("Pick at least one chat to send to.")
        failures = {}
        for chat_id in destinations:
            problem = await self._deliver(
                chat_id, partial(self.client.send_message, chat_id, text)
            )
            if problem:
                failures[chat_id] = problem
        return failures

    async def _on_message(self, event) -> None:
        key = (event.chat_id, event.message.id)
        if key in self._seen or self._came_from_us(event.message):
            return
        self._seen[key] = None
        if len(self._seen) > REMEMBERED_MESSAGES:
            self._seen.popitem(last=False)
        self._queue.put_nowait(event.message)

    def _came_from_us(self, message) -> bool:
        """A channel copies its posts into its linked group, which can start a loop."""
        header = message.fwd_from
        if not header or not header.from_id:
            return False
        return utils.get_peer_id(header.from_id) in self._destinations

    async def _work(self) -> None:
        while True:
            message = await self._queue.get()
            for chat_id in self._destinations:
                problem = await self._deliver(
                    chat_id, partial(self._pass_on, chat_id, message)
                )
                if problem:
                    self.failed += 1
                    self.on_status(f"{self._name(chat_id)}: {problem}")
                else:
                    self.sent += 1
                    self.on_status(f"Sent to {self._name(chat_id)}")

    async def _pass_on(self, chat_id: int, message) -> None:
        if self._keep_author:
            await self.client.forward_messages(chat_id, message)
        else:
            await self.client.send_message(chat_id, message)

    async def _deliver(self, chat_id: int, send) -> str | None:
        """Try one send. Returns what went wrong, or None if it worked."""
        async with self._sending:
            for _ in range(MAX_ATTEMPTS):
                try:
                    await send()
                    await self.sleep(self.delay)
                    return None
                except errors.SlowModeWaitError as error:
                    # Only this chat is blocked, so don't hold up the others.
                    return describe(error)
                except errors.FloodWaitError as error:
                    logger.warning("Flood wait of %s seconds", error.seconds)
                    self.on_status(describe(error))
                    await self.sleep(error.seconds + 1)
                except Exception as error:
                    logger.exception("Could not send to %s", chat_id)
                    return describe(error)
        return "Telegram kept asking us to wait, so this message was skipped."

    def _name(self, chat_id: int) -> str:
        return self.names.get(chat_id, str(chat_id))
