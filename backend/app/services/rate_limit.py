import asyncio
import time
from collections import deque


class RateLimiter:
    """Allows a number of requests in any window of time, first come first served."""

    def __init__(self, limit: int, window: float = 60) -> None:
        self._limit = limit
        self._window = window
        self._sent: deque[float] = deque()
        self._paused_until = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while (wait := self._wait()) > 0:
                await asyncio.sleep(wait)
            self._sent.append(time.monotonic())

    def pause(self, seconds: float) -> None:
        """Hold back every request, after the provider asked us to slow down."""
        self._paused_until = max(self._paused_until, time.monotonic() + seconds)

    def _wait(self) -> float:
        now = time.monotonic()
        while self._sent and self._sent[0] <= now - self._window:
            self._sent.popleft()
        wait = self._paused_until - now
        if len(self._sent) >= self._limit:
            wait = max(wait, self._sent[0] + self._window - now)
        return wait
