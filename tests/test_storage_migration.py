"""Storage migration from integration v0.1 (schema v1)."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from custom_components.filter_runtime.store import (
    FilterRuntimeStore,
    RuntimeStorage,
    fresh_period_payload,
    migrate_v1_payload,
)

V1_SAMPLE = {
    "last_change_date": "2026-11-18",
    "accumulated_seconds": 7200.0,
    "open_run_started_at": None,
    "open_run_included_heat": False,
    "last_seen_at": "2026-11-19T10:00:00+00:00",
    "threshold_hours": 400.0,
    "post_heat_overrun_minutes": 1.5,
    "threshold_alert_sent": False,
    "heads_up_sent": False,
    "last_reminder_at": None,
    "last_alert_at": None,
    "last_alert_label": None,
    "filter_history": [],
}


def test_migrate_v1_payload_unlogged_hours(hass) -> None:
    out = migrate_v1_payload(hass, dict(V1_SAMPLE))
    assert out["unlogged_runtime_hours"] == pytest.approx(2.0)
    assert out["blower_runs"] == []
    assert "last_change_date" not in out
    assert "filter_installed_at" in out


@pytest.mark.asyncio
async def test_store_async_migrate_func_v1(hass) -> None:
    store = FilterRuntimeStore(hass, "migrate_test_entry")
    out = await store._async_migrate_func(1, 1, dict(V1_SAMPLE))
    assert out["unlogged_runtime_hours"] == pytest.approx(2.0)
    assert out["blower_runs"] == []


@pytest.mark.asyncio
async def test_store_async_migrate_unknown_version(hass) -> None:
    store = FilterRuntimeStore(hass, "v99")
    out = await store._async_migrate_func(99, 3, dict(V1_SAMPLE))
    assert out["filter_installed_at"]
    assert out["unlogged_runtime_hours"] == pytest.approx(2.0)


@pytest.mark.asyncio
async def test_store_async_migrate_corrupt_type(hass) -> None:
    store = FilterRuntimeStore(hass, "bad")
    out = await store._async_migrate_func(1, 1, "not-a-dict")
    assert out == fresh_period_payload(hass)


@pytest.mark.asyncio
async def test_runtime_storage_applies_migrated_payload(hass, monkeypatch) -> None:
    storage = RuntimeStorage(hass, "runtime_storage_v1")
    migrated = migrate_v1_payload(hass, dict(V1_SAMPLE))
    storage._store.async_load = AsyncMock(return_value=migrated)
    data = await storage.async_load()
    assert data.unlogged_runtime_hours == pytest.approx(2.0)
    assert data.blower_runs == []


@pytest.mark.asyncio
async def test_runtime_storage_corrupt_period_resets(hass, monkeypatch) -> None:
    storage = RuntimeStorage(hass, "runtime_corrupt")
    storage._store.async_load = AsyncMock(return_value={"filter_installed_at": "broken"})
    data = await storage.async_load()
    assert data.unlogged_runtime_hours == 0.0
    assert data.blower_runs == []