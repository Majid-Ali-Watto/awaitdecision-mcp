"""A sliding-window limit, kept in memory: the app runs as one process."""

import threading
import time
from collections import deque


class RateLimit:
    """At most ``limit`` events in any ``window`` seconds."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit, self.window = limit, window
        self.times: deque[float] = deque()
        self.lock = threading.Lock()

    def take(self) -> float:
        """0 if an event may happen now (and counts it), else the seconds until one may."""
        with self.lock:
            now = time.monotonic()
            while self.times and now - self.times[0] >= self.window:
                self.times.popleft()
            if len(self.times) >= self.limit:
                return self.window - (now - self.times[0])
            self.times.append(now)
            return 0.0

    def give_back(self) -> None:
        """Uncounts the last event, for a call that was refused after it was counted."""
        with self.lock:
            if self.times:
                self.times.pop()
