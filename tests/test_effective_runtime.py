"""Effective runtime includes open blower intervals (for alerts + UI)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from custom_components.filter_runtime.runtime import (
    AlertState,
    RuntimeAccumulator,
    should_send_heads_up,
)

from tests.test_runtime import sample, t0


def test_effective_seconds_during_open_run() -> None:
    acc = RuntimeAccumulator(post_heat_overrun_seconds=60.0)
    start = t0()
    acc.apply_sample(sample(start, True, False))
    mid = start + timedelta(minutes=4)
    assert acc.effective_seconds(mid) == pytest.approx(4 * 60)
    assert acc.total_hours() == pytest.approx(0)


def test_effective_hours_triggers_heads_up_sooner() -> None:
    acc = RuntimeAccumulator(post_heat_overrun_seconds=0.0)
    start = t0()
    acc.apply_sample(sample(start, True, False))
    # 90% of 1 h threshold; 55 min open run exceeds heads-up but not full threshold.
    at = start + timedelta(minutes=55)
    hours = acc.effective_hours(at)
    assert hours >= 1.0 * 0.9
    assert should_send_heads_up(hours, 1.0, 90.0, AlertState())
    assert hours < 1.0