import asyncio
import time

from app.services.rate_limit import RateLimiter


def test_never_exceeds_the_limit_in_any_window() -> None:
    async def main() -> list[float]:
        limiter = RateLimiter(3, window=0.2)
        times = []

        async def request() -> None:
            await limiter.acquire()
            times.append(time.monotonic())

        await asyncio.gather(*(request() for _ in range(8)))
        return times

    times = asyncio.run(main())
    # The first three go at once
    assert times[2] - times[0] < 0.1
    for earlier, later in zip(times, times[3:]):
        assert later - earlier >= 0.18


def test_pause_holds_back_every_request() -> None:
    async def main() -> float:
        limiter = RateLimiter(100)
        limiter.pause(0.2)
        start = time.monotonic()
        await asyncio.gather(limiter.acquire(), limiter.acquire())
        return time.monotonic() - start

    assert asyncio.run(main()) >= 0.18
