"""A sliding-window limit, kept in memory: the app runs as one process."""

import threading
import time
from collections import deque


class RateLimit:
    """At most ``limit`` events in any ``window`` seconds."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit, self.window = limit, window
        self.events: deque[tuple[int, float]] = deque()  # (ticket, monotonic time), oldest first
        self.last_ticket = 0
        self.lock = threading.Lock()

    def _prune(self, now: float) -> None:
        while self.events and now - self.events[0][1] >= self.window:
            self.events.popleft()

    def wait(self) -> float:
        """0 if an event may happen now, else the seconds until one may. Counts nothing."""
        with self.lock:
            now = time.monotonic()
            self._prune(now)
            if len(self.events) < self.limit:
                return 0.0
            return self.window - (now - self.events[0][1])

    def take(self) -> int | None:
        """Counts an event if one may happen now and returns its ticket; None when the limit is reached."""
        with self.lock:
            now = time.monotonic()
            self._prune(now)
            if len(self.events) >= self.limit:
                return None
            self.last_ticket += 1
            self.events.append((self.last_ticket, now))
            return self.last_ticket

    def give_back(self, ticket: int) -> None:
        """Uncounts the event with this ticket, for a call that was refused after it was counted."""
        with self.lock:
            self.events = deque(event for event in self.events if event[0] != ticket)
