"""In-process event bus and single-use stream tickets (live status over SSE; D0-4, security-model T-1.5).

Worker threads publish; each SSE connection owns an asyncio queue fed with `loop.call_soon_threadsafe`.
Tickets are random, single-use, bound to the session that asked for one and to one purpose, and expire after
30 s. They live only in memory (an API restart invalidates them, which is fine: the SPA asks again).
"""

from __future__ import annotations

import asyncio
import hashlib
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any

TICKET_TTL = 30.0
QUEUE_MAX = 500


class EventBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_MAX)
        with self._lock:
            self._subs.add((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs = {(loop, sq) for loop, sq in self._subs if sq is not q}

    def publish(self, event: str, data: Any) -> None:
        with self._lock:
            subs = list(self._subs)
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(_offer, q, (event, data))
            except RuntimeError:  # loop closed
                self.unsubscribe(q)

    @property
    def subscribers(self) -> int:
        with self._lock:
            return len(self._subs)


def _offer(q: asyncio.Queue, item: tuple[str, Any]) -> None:
    if q.full():  # a stalled client: drop the oldest, the next instance event carries full state anyway
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            pass
    q.put_nowait(item)


@dataclass
class Ticket:
    session_hash: str
    purpose: str
    expires: float


class Tickets:
    def __init__(self, clock=time.monotonic) -> None:
        self._lock = threading.Lock()
        self._tickets: dict[str, Ticket] = {}
        self.clock = clock

    @staticmethod
    def _key(ticket: str) -> str:
        return hashlib.sha256(ticket.encode()).hexdigest()

    def issue(self, session_token: str, purpose: str) -> str:
        ticket = secrets.token_urlsafe(32)
        now = self.clock()
        with self._lock:
            self._tickets = {k: t for k, t in self._tickets.items() if t.expires > now}
            self._tickets[self._key(ticket)] = Ticket(self._key(session_token), purpose, now + TICKET_TTL)
        return ticket

    def redeem(self, ticket: str, purpose: str) -> str | None:
        """The session-token hash the ticket was issued to, or None. Always consumes the ticket."""
        with self._lock:
            entry = self._tickets.pop(self._key(ticket or ""), None)
        if entry is None or entry.purpose != purpose or entry.expires <= self.clock():
            return None
        return entry.session_hash
