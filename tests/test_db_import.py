"""SQLite import from tray app database."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from custom_components.filter_runtime.db_import import import_from_sqlite


def _write_db(path, lcd="2026-11-18", seconds=7200.0, with_intervals=False) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE runtime_period (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_change_date TEXT NOT NULL,
            accumulated_seconds REAL NOT NULL DEFAULT 0,
            open_run_started_at TEXT,
            open_run_included_heat INTEGER NOT NULL DEFAULT 0,
            last_seen_at TEXT,
            threshold_alert_sent INTEGER NOT NULL DEFAULT 0,
            heads_up_sent INTEGER NOT NULL DEFAULT 0,
            last_reminder_at TEXT,
            last_alert_at TEXT,
            last_alert_label TEXT
        );
        CREATE TABLE blower_interval (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            period_id INTEGER NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT NOT NULL,
            seconds REAL NOT NULL,
            included_heat INTEGER NOT NULL
        );
        """
    )
    conn.execute(
        "INSERT INTO runtime_period (id, last_change_date, accumulated_seconds) VALUES (1, ?, ?)",
        (lcd, seconds),
    )
    if with_intervals:
        conn.execute(
            "INSERT INTO blower_interval (period_id, started_at, ended_at, seconds, included_heat) "
            "VALUES (1, ?, ?, ?, 0)",
            (
                "2026-11-18T10:00:00+00:00",
                "2026-11-18T11:00:00+00:00",
                3600.0,
            ),
        )
    conn.commit()
    conn.close()


def test_import_from_sqlite(tmp_path) -> None:
    db = tmp_path / "filter_runtime.db"
    _write_db(db, seconds=3666.0)
    row = import_from_sqlite(db, tz=ZoneInfo("America/New_York"))
    assert row.filter_installed_at.date() == date(2026, 11, 18)
    assert row.accumulated_seconds == pytest.approx(3666.0)


def test_import_blower_intervals(tmp_path) -> None:
    db = tmp_path / "filter_runtime.db"
    _write_db(db, with_intervals=True)
    row = import_from_sqlite(db)
    assert len(row.blower_runs) == 1
    assert row.blower_runs[0]["seconds"] == pytest.approx(3600.0)


def test_import_missing_file(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        import_from_sqlite(tmp_path / "nope.db")