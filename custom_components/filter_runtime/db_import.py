"""One-time import from the tray app's filter_runtime.db (SQLite)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

from .run_log import run_row


@dataclass
class ImportedPeriod:
    filter_installed_at: datetime
    accumulated_seconds: float
    open_run_started_at: datetime | None
    open_run_included_heat: bool
    last_seen_at: datetime | None
    threshold_alert_sent: bool
    heads_up_sent: bool
    last_reminder_at: datetime | None
    blower_runs: list[dict[str, Any]] = field(default_factory=list)


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s)


def _install_datetime_from_date(change_date: date, tz) -> datetime:
    local = datetime.combine(change_date, time.min, tzinfo=tz)
    if local.tzinfo:
        return local.astimezone(timezone.utc)
    return local.replace(tzinfo=timezone.utc)


def import_from_sqlite(path: str | Path, tz=None) -> ImportedPeriod:
    """Read period row and blower intervals from the tray app database."""
    db_path = Path(path)
    if not db_path.is_file():
        raise FileNotFoundError(f"Database not found: {db_path}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM runtime_period WHERE id = 1").fetchone()
        if row is None:
            raise ValueError("No runtime_period row in database")
        lcd = date.fromisoformat(row["last_change_date"])
        if tz is not None:
            install_at = _install_datetime_from_date(lcd, tz)
        else:
            install_at = datetime.combine(lcd, time.min, tzinfo=timezone.utc)

        runs: list[dict[str, Any]] = []
        try:
            interval_rows = conn.execute(
                "SELECT started_at, ended_at, seconds, included_heat "
                "FROM blower_interval WHERE period_id = 1 ORDER BY id"
            ).fetchall()
        except sqlite3.Error:
            interval_rows = []
        for ir in interval_rows:
            started = _parse_iso(ir["started_at"])
            ended = _parse_iso(ir["ended_at"])
            if started is None or ended is None:
                continue
            runs.append(
                run_row(
                    started,
                    ended,
                    float(ir["seconds"]),
                    bool(ir["included_heat"]),
                )
            )
        result = ImportedPeriod(
            filter_installed_at=install_at,
            accumulated_seconds=float(row["accumulated_seconds"]),
            open_run_started_at=_parse_iso(row["open_run_started_at"]),
            open_run_included_heat=bool(row["open_run_included_heat"]),
            last_seen_at=_parse_iso(row["last_seen_at"]),
            threshold_alert_sent=bool(row["threshold_alert_sent"]),
            heads_up_sent=bool(row["heads_up_sent"]),
            last_reminder_at=_parse_iso(row["last_reminder_at"]),
            blower_runs=runs,
        )
    finally:
        conn.close()
    return result