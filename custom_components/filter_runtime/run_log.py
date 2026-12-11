"""Blower run history and totals since filter install time."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return _utc(datetime.fromisoformat(s))


def run_contribution_seconds(
    started_at: datetime,
    ended_at: datetime,
    install_at: datetime,
    included_heat: bool,
    post_heat_overrun_seconds: float,
) -> float:
    """Seconds from one closed run that count after filter install."""
    start = _utc(started_at)
    end = _utc(ended_at)
    install = _utc(install_at)
    if end <= install:
        return 0.0
    effective_start = max(start, install)
    duration = max(0.0, (end - effective_start).total_seconds())
    if included_heat:
        duration += post_heat_overrun_seconds
    return duration


def open_run_seconds(
    started_at: datetime | None,
    install_at: datetime,
    now: datetime,
    fan_on: bool,
) -> float:
    if not fan_on or started_at is None:
        return 0.0
    effective_start = max(_utc(started_at), _utc(install_at))
    return max(0.0, (_utc(now) - effective_start).total_seconds())


def sum_logged_seconds(
    runs: list[dict[str, Any]],
    install_at: datetime,
    post_heat_overrun_seconds: float,
) -> float:
    total = 0.0
    install = _utc(install_at)
    for row in runs:
        started = _parse_iso(row.get("started_at"))
        ended = _parse_iso(row.get("ended_at"))
        if started is None or ended is None:
            continue
        total += run_contribution_seconds(
            started,
            ended,
            install,
            bool(row.get("included_heat")),
            post_heat_overrun_seconds,
        )
    return total


def history_covers_install(
    runs: list[dict[str, Any]],
    install_at: datetime,
) -> bool:
    """False when install time is before the oldest stored run (data may be incomplete)."""
    if not runs:
        return False
    install = _utc(install_at)
    oldest = min(
        _parse_iso(r["started_at"])  # type: ignore[type-var]
        for r in runs
        if r.get("started_at")
    )
    return install >= oldest


def total_runtime_seconds(
    *,
    runs: list[dict[str, Any]],
    install_at: datetime,
    post_heat_overrun_seconds: float,
    unlogged_hours: float,
    open_started_at: datetime | None,
    fan_on: bool,
    now: datetime,
) -> tuple[float, bool]:
    """Logged + open + unlogged. Second value: history covers install time."""
    logged = sum_logged_seconds(runs, install_at, post_heat_overrun_seconds)
    open_sec = open_run_seconds(open_started_at, install_at, now, fan_on)
    total = logged + open_sec + unlogged_hours * 3600.0
    covers = history_covers_install(runs, install_at)
    return total, covers


def trim_runs(runs: list[dict[str, Any]], retain_days: int, now: datetime) -> list[dict[str, Any]]:
    cutoff = _utc(now) - timedelta(days=retain_days)
    kept: list[dict[str, Any]] = []
    for row in runs:
        ended = _parse_iso(row.get("ended_at"))
        if ended is not None and ended < cutoff:
            continue
        kept.append(row)
    return kept


def run_row(
    started_at: datetime,
    ended_at: datetime,
    seconds: float,
    included_heat: bool,
) -> dict[str, Any]:
    return {
        "started_at": _utc(started_at).isoformat(),
        "ended_at": _utc(ended_at).isoformat(),
        "seconds": float(seconds),
        "included_heat": bool(included_heat),
    }