"""A small in-process limit on how often one address may POST.

There are no accounts, no sessions and one free instance, so the cheapest thing
that stops a script filling the board, the chat or the report queue is a
dictionary of recent POST times per address. No Redis, no extra package, no
service to pay for.

What it is not: a security boundary. One address is not one person (a phone
network can share one), and an attacker with many addresses gets past any
per-address limit. The checks that actually protect a case stay where they are:
the code you must type to delete it, the owner token, the admin key.

`now` is passed in so the tests move the clock instead of sleeping.
"""

import time
from collections import deque


class RateLimit:
    """Allow `limit` hits per `window_seconds`, counted per key."""

    def __init__(
        self,
        limit: int,
        window_seconds: float = 60.0,
        max_keys: int = 5000,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque] = {}

    @property
    def enabled(self) -> bool:
        """A limit of 0 turns the whole thing off. The tests use that."""
        return self.limit > 0

    def allow(self, key: str, now: float | None = None) -> bool:
        """Count this hit against `key` and say whether it is allowed."""
        if not self.enabled:
            return True
        moment = time.monotonic() if now is None else now
        cutoff = moment - self.window_seconds
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] < cutoff:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(moment)
        if len(self._hits) > self.max_keys:
            self._forget_quiet(cutoff)
        return True

    def _forget_quiet(self, cutoff: float) -> None:
        """Drop addresses with nothing in the window, so memory cannot grow for ever."""
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] < cutoff]:
            del self._hits[key]

    def reset(self) -> None:
        self._hits.clear()
