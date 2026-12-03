"""Small in-process guards: failed-login limits and one-time download tickets.

ponytail: kept in memory, so they reset on restart and aren't shared between server instances.
Fine for one Render instance; move them to Postgres or Redis if you run more than one.
"""

import secrets
import time
from collections import defaultdict, deque

MAX_FAILS = 5            # failed logins allowed...
WINDOW = 15 * 60         # ...per 15 minutes, per email and per IP address
TICKET_SECONDS = 60      # a download link works once, within a minute


class LoginLimiter:
    def __init__(self, max_fails: int = MAX_FAILS, window: float = WINDOW):
        self.max_fails, self.window = max_fails, window
        self.fails: dict[str, deque] = defaultdict(deque)

    def _recent(self, key: str) -> deque:
        q, cutoff = self.fails[key], time.monotonic() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def blocked(self, *keys: str) -> int:
        """Seconds until the caller may try again (0 = allowed)."""
        waits = [int(self.window - (time.monotonic() - q[0])) + 1 for k in keys if len(q := self._recent(k)) >= self.max_fails]
        return max(waits, default=0)

    def failed(self, *keys: str) -> None:
        for k in keys:
            self._recent(k).append(time.monotonic())

    def succeeded(self, *keys: str) -> None:
        for k in keys:
            self.fails.pop(k, None)


class Tickets:
    """Links can't carry an Authorization header, so a download gets a one-use, one-minute ticket
    instead of putting the 30-day session token in the URL."""

    def __init__(self, ttl: float = TICKET_SECONDS):
        self.ttl, self.items = ttl, {}

    def issue(self, user_id: str) -> str:
        now = time.monotonic()
        self.items = {k: v for k, v in self.items.items() if v[1] > now}  # drop expired ones
        t = secrets.token_urlsafe(24)
        self.items[t] = (user_id, now + self.ttl)
        return t

    def redeem(self, ticket: str) -> str | None:
        user_id, expires = self.items.pop(ticket, (None, 0))
        return user_id if expires > time.monotonic() else None


limiter = LoginLimiter()
tickets = Tickets()
