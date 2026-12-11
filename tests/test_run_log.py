"""Run log totals since filter install."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.filter_runtime.run_log import (
    history_covers_install,
    run_row,
    total_runtime_seconds,
    trim_runs,
)


def t0() -> datetime:
    return datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def test_total_includes_unlogged_and_open_run() -> None:
    install = t0()
    now = install + timedelta(hours=2)
    runs = [run_row(install, install + timedelta(hours=1), 3600.0, False)]
    total, _ = total_runtime_seconds(
        runs=runs,
        install_at=install,
        post_heat_overrun_seconds=0.0,
        unlogged_hours=10.0,
        open_started_at=install + timedelta(hours=1, minutes=30),
        fan_on=True,
        now=now,
    )
    # 1h logged + 0.5h open + 10h unlogged
    assert total == pytest.approx((1 + 0.5 + 10) * 3600)


def test_install_moved_back_uses_only_runs_after_install() -> None:
    install = t0() + timedelta(hours=5)
    run_start = t0()
    run_end = t0() + timedelta(hours=2)
    runs = [run_row(run_start, run_end, 7200.0, False)]
    total, covers = total_runtime_seconds(
        runs=runs,
        install_at=install,
        post_heat_overrun_seconds=0.0,
        unlogged_hours=0.0,
        open_started_at=None,
        fan_on=False,
        now=install + timedelta(hours=1),
    )
    assert total == pytest.approx(0)
    assert covers is True


def test_history_covers_install() -> None:
    install = t0()
    runs = [run_row(install - timedelta(hours=1), install + timedelta(hours=1), 7200.0, False)]
    assert history_covers_install(runs, install) is True
    assert history_covers_install(runs, install - timedelta(hours=2)) is False


def test_trim_keeps_two_year_window() -> None:
    now = t0() + timedelta(days=800)
    old = run_row(now - timedelta(days=900), now - timedelta(days=899), 60.0, False)
    new = run_row(now - timedelta(days=10), now - timedelta(days=9), 60.0, False)
    trimmed = trim_runs([old, new], 730, now)
    assert len(trimmed) == 1