"""The sliding-window limit on writes: what counts, what a refused call gives back, and when slots come back."""

from awaitdecision_mcp.mcp_server import rate_limit
from awaitdecision_mcp.mcp_server.rate_limit import RateLimit


def test_give_back_removes_the_events_own_ticket(monkeypatch):
    clock = iter([0.0, 1.0, 2.0, 2.0, 2.0])
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: next(clock))
    limit = RateLimit(2, 60)
    first = limit.take()
    second = limit.take()
    assert (first, second) == (1, 2)
    assert limit.take() is None  # full

    limit.give_back(first)  # the first call was refused later: its slot is free, the second call still counts
    assert limit.take() is not None
    assert limit.take() is None


def test_wait_reports_without_counting(monkeypatch):
    clock = iter([0.0, 0.0, 10.0, 10.0])
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: next(clock))
    limit = RateLimit(1, 60)
    assert limit.wait() == 0.0
    assert limit.take() == 1
    assert limit.wait() == 50.0  # 60 seconds after the event at 0, seen at 10
    assert len(limit.events) == 1


def test_old_events_leave_the_window(monkeypatch):
    clock = iter([0.0, 61.0])
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: next(clock))
    limit = RateLimit(1, 60)
    assert limit.take() == 1
    assert limit.take() == 2  # the first event is 61 seconds old
