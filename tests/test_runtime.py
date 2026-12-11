"""Unit tests for runtime accumulation (ported from hvac-runtime-monitor)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from custom_components.filter_runtime.runtime import (
    AlertState,
    FanSample,
    RuntimeAccumulator,
    apply_event_stream,
    should_send_heads_up,
    should_send_threshold_alert,
)


def t0() -> datetime:
    return datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def sample(at, blowing: bool, heating: bool) -> FanSample:
    return FanSample(at=at, blowing=blowing, heating=heating)


def test_fan_only_no_overrun() -> None:
    acc = RuntimeAccumulator(post_heat_overrun_seconds=60.0)
    start = t0()
    acc.apply_sample(sample(start, True, False))
    end = start + timedelta(minutes=5)
    closed = acc.apply_sample(sample(end, False, False))
    assert len(closed) == 1
    assert closed[0][2] == pytest.approx(300.0)
    assert acc.accumulated_seconds == pytest.approx(300.0)


def test_heat_run_adds_overrun() -> None:
    acc = RuntimeAccumulator(post_heat_overrun_seconds=60.0)
    start = t0()
    acc.apply_sample(sample(start, True, True))
    mid = start + timedelta(minutes=10)
    acc.apply_sample(sample(mid, True, False))
    end = start + timedelta(minutes=14)
    closed = acc.apply_sample(sample(end, False, False))
    assert closed[0][3] is True
    assert closed[0][2] == pytest.approx(14 * 60 + 60)


def test_heat_flag_set_mid_run() -> None:
    acc = RuntimeAccumulator(post_heat_overrun_seconds=60.0)
    start = t0()
    acc.apply_sample(sample(start, True, False))
    acc.apply_sample(sample(start + timedelta(minutes=1), True, True))
    end = start + timedelta(minutes=3)
    closed = acc.apply_sample(sample(end, False, False))
    assert closed[0][3] is True
    assert closed[0][2] == pytest.approx(180 + 60)


def test_threshold_and_heads_up() -> None:
    alert = AlertState()
    now = t0()
    assert should_send_heads_up(360.0, 400.0, 90.0, alert)
    assert not should_send_heads_up(359.0, 400.0, 90.0, alert)
    alert.heads_up_sent = True
    assert not should_send_heads_up(390.0, 400.0, 90.0, alert)

    alert2 = AlertState()
    assert should_send_threshold_alert(400.0, 400.0, alert2, now, 24)
    alert2.threshold_alert_sent = True
    alert2.last_reminder_at = now
    assert not should_send_threshold_alert(401.0, 400.0, alert2, now, 24)
    assert should_send_threshold_alert(
        401.0, 400.0, alert2, now + timedelta(hours=25), 24
    )


def test_event_stream_sequence() -> None:
    acc = RuntimeAccumulator(post_heat_overrun_seconds=60.0)
    base = t0()
    events = [
        sample(base, True, True),
        sample(base + timedelta(minutes=13), False, False),
        sample(base + timedelta(minutes=20), True, False),
        sample(base + timedelta(minutes=20, seconds=42), False, False),
    ]
    apply_event_stream(acc, events)
    assert acc.accumulated_seconds == pytest.approx(13 * 60 + 60 + 42)