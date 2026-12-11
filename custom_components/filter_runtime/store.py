"""Persistent runtime state via Home Assistant Store."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timezone
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DEFAULT_HEADS_UP_ENABLED,
    DEFAULT_HEADS_UP_PERCENT,
    DEFAULT_POST_HEAT_OVERRUN_MINUTES,
    DEFAULT_THRESHOLD_HOURS,
    RUN_LOG_RETENTION_DAYS,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .run_log import run_row, trim_runs
from .validation import normalize_threshold_hours, normalize_unlogged_hours

_LOGGER = logging.getLogger(__name__)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s)


def _default_install_at(hass: HomeAssistant) -> datetime:
    local_start = dt_util.start_of_local_day(dt_util.now())
    return dt_util.as_utc(local_start)


def filter_installed_from_change_date(hass: HomeAssistant, change_date: date) -> str:
    """v0.1 last_change_date → local midnight as UTC ISO."""
    local = datetime.combine(
        change_date,
        time.min,
        tzinfo=dt_util.get_time_zone(hass.config.time_zone),
    )
    return _iso(dt_util.as_utc(local))  # type: ignore[return-value]


def migrate_v1_payload(hass: HomeAssistant, raw: dict[str, Any]) -> dict[str, Any]:
    """Migrate storage v1 (integration v0.1) to v2 schema."""
    out = dict(raw)
    if "filter_installed_at" not in out:
        lcd = out.get("last_change_date") or date.today().isoformat()
        try:
            change_date = date.fromisoformat(str(lcd))
        except ValueError:
            change_date = date.today()
        out["filter_installed_at"] = filter_installed_from_change_date(hass, change_date)
        out.pop("last_change_date", None)
    out.setdefault("blower_runs", [])
    out.setdefault("unlogged_runtime_hours", 0.0)
    acc = float(out.get("accumulated_seconds") or 0.0)
    if acc > 0 and not out.get("blower_runs"):
        out["unlogged_runtime_hours"] = acc / 3600.0
    return normalize_period_payload(out)


def normalize_period_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Ensure required v2 keys exist; drop unknown keys later at load."""
    out = dict(raw)
    out.setdefault("filter_installed_at", _iso(datetime.now(timezone.utc)))
    out.setdefault("unlogged_runtime_hours", 0.0)
    out.setdefault("blower_runs", [])
    out.setdefault("accumulated_seconds", 0.0)
    out.setdefault("threshold_hours", DEFAULT_THRESHOLD_HOURS)
    out.setdefault("post_heat_overrun_minutes", DEFAULT_POST_HEAT_OVERRUN_MINUTES)
    out.setdefault("open_run_included_heat", False)
    out.setdefault("threshold_alert_sent", False)
    out.setdefault("heads_up_sent", False)
    out.setdefault("heads_up_enabled", DEFAULT_HEADS_UP_ENABLED)
    out.setdefault("heads_up_percent", DEFAULT_HEADS_UP_PERCENT)
    if out.get("filter_history") is None:
        out["filter_history"] = []
    out["threshold_hours"] = normalize_threshold_hours(float(out["threshold_hours"]))
    out["unlogged_runtime_hours"] = normalize_unlogged_hours(
        float(out["unlogged_runtime_hours"])
    )
    return out


def fresh_period_payload(hass: HomeAssistant) -> dict[str, Any]:
    return normalize_period_payload(
        {
            "filter_installed_at": _iso(_default_install_at(hass)),
            "filter_history": [],
            "blower_runs": [],
        }
    )


class FilterRuntimeStore(Store[dict[str, Any]]):
    """Store with v1 → v2 migration."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        super().__init__(
            hass,
            STORAGE_VERSION,
            f"{STORAGE_KEY}.{entry_id}",
        )
        self._hass = hass

    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: Any,
    ) -> dict[str, Any]:
        if not isinstance(old_data, dict):
            _LOGGER.warning(
                "Filter Runtime storage %s had non-dict data at version %s.%s; resetting",
                self.key,
                old_major_version,
                old_minor_version,
            )
            return fresh_period_payload(self._hass)

        if old_major_version == STORAGE_VERSION:
            return normalize_period_payload(old_data)

        if old_major_version == 1:
            _LOGGER.info(
                "Migrating Filter Runtime storage %s from v1.%s to v%s",
                self.key,
                old_minor_version,
                STORAGE_VERSION,
            )
            return migrate_v1_payload(self._hass, old_data)

        _LOGGER.warning(
            "Filter Runtime storage %s unknown major version %s.%s; best-effort migration",
            self.key,
            old_major_version,
            old_minor_version,
        )
        if "last_change_date" in old_data and "filter_installed_at" not in old_data:
            return migrate_v1_payload(self._hass, old_data)
        merged = normalize_period_payload(old_data)
        if "filter_installed_at" not in old_data:
            merged["filter_installed_at"] = _iso(_default_install_at(self._hass))
        return merged


@dataclass
class PeriodData:
    filter_installed_at: str
    unlogged_runtime_hours: float = 0.0
    blower_runs: list[dict[str, Any]] = field(default_factory=list)
    accumulated_seconds: float = 0.0
    open_run_started_at: str | None = None
    open_run_included_heat: bool = False
    last_seen_at: str | None = None
    threshold_hours: float = DEFAULT_THRESHOLD_HOURS
    post_heat_overrun_minutes: float = DEFAULT_POST_HEAT_OVERRUN_MINUTES
    threshold_alert_sent: bool = False
    heads_up_sent: bool = False
    heads_up_enabled: bool = DEFAULT_HEADS_UP_ENABLED
    heads_up_percent: float = DEFAULT_HEADS_UP_PERCENT
    last_reminder_at: str | None = None
    last_alert_at: str | None = None
    last_alert_label: str | None = None
    filter_history: list[dict[str, Any]] | None = None

    def filter_installed(self) -> datetime:
        return _parse_iso(self.filter_installed_at)  # type: ignore[return-value]

    def open_run_started(self) -> datetime | None:
        return _parse_iso(self.open_run_started_at)

    def last_seen(self) -> datetime | None:
        return _parse_iso(self.last_seen_at)

    def last_reminder(self) -> datetime | None:
        return _parse_iso(self.last_reminder_at)


class RuntimeStorage:
    """HA-backed persistence for one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._hass = hass
        self._store = FilterRuntimeStore(hass, entry_id)
        self._data: PeriodData | None = None

    async def async_load(self, default_change_date: date | None = None) -> PeriodData:
        try:
            raw = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.error(
                "Filter Runtime storage load failed (%s); starting fresh",
                err,
            )
            raw = None
        if raw is None:
            if default_change_date:
                install = filter_installed_from_change_date(self._hass, default_change_date)
            else:
                install = _iso(_default_install_at(self._hass))
            self._data = PeriodData(
                filter_installed_at=install,  # type: ignore[arg-type]
                filter_history=[],
                blower_runs=[],
            )
        else:
            raw = normalize_period_payload(raw)
            try:
                self._data = PeriodData(
                    **{k: v for k, v in raw.items() if k in PeriodData.__dataclass_fields__}
                )
            except TypeError as err:
                _LOGGER.error(
                    "Filter Runtime storage corrupt (%s); starting fresh",
                    err,
                )
                install = _iso(_default_install_at(self._hass))
                self._data = PeriodData(
                    filter_installed_at=install,  # type: ignore[arg-type]
                    filter_history=[],
                    blower_runs=[],
                )
        return self._data

    @property
    def data(self) -> PeriodData:
        assert self._data is not None
        return self._data

    async def async_save(self) -> None:
        assert self._data is not None
        await self._store.async_save(asdict(self._data))

    def append_blower_run(
        self,
        started_at: datetime,
        ended_at: datetime,
        seconds: float,
        included_heat: bool,
    ) -> None:
        runs = self.data.blower_runs
        runs.append(run_row(started_at, ended_at, seconds, included_heat))
        self.data.blower_runs = trim_runs(
            runs, RUN_LOG_RETENTION_DAYS, datetime.now(timezone.utc)
        )

    def replace_blower_runs(self, runs: list[dict[str, Any]]) -> None:
        self.data.blower_runs = trim_runs(
            runs, RUN_LOG_RETENTION_DAYS, datetime.now(timezone.utc)
        )

    @callback
    def update_from_service(
        self,
        *,
        filter_installed_at: datetime | None = None,
        unlogged_runtime_hours: float | None = None,
        accumulated_seconds: float | None = None,
        open_run_started_at: datetime | None = None,
        open_run_included_heat: bool | None = None,
        last_seen_at: datetime | None = None,
        threshold_hours: float | None = None,
        post_heat_overrun_minutes: float | None = None,
        threshold_alert_sent: bool | None = None,
        heads_up_sent: bool | None = None,
        heads_up_enabled: bool | None = None,
        heads_up_percent: float | None = None,
        last_reminder_at: datetime | None = None,
        last_alert_at: datetime | None = None,
        last_alert_label: str | None = None,
        clear_open: bool = False,
    ) -> None:
        d = self.data
        if filter_installed_at is not None:
            d.filter_installed_at = _iso(filter_installed_at)  # type: ignore[assignment]
        if unlogged_runtime_hours is not None:
            d.unlogged_runtime_hours = unlogged_runtime_hours
        if accumulated_seconds is not None:
            d.accumulated_seconds = accumulated_seconds
        if clear_open:
            d.open_run_started_at = None
            d.open_run_included_heat = False
        elif open_run_started_at is not None:
            d.open_run_started_at = _iso(open_run_started_at)
            if open_run_included_heat is not None:
                d.open_run_included_heat = open_run_included_heat
        elif open_run_included_heat is not None:
            d.open_run_included_heat = open_run_included_heat
        if last_seen_at is not None:
            d.last_seen_at = _iso(last_seen_at)
        if threshold_hours is not None:
            d.threshold_hours = threshold_hours
        if post_heat_overrun_minutes is not None:
            d.post_heat_overrun_minutes = post_heat_overrun_minutes
        if threshold_alert_sent is not None:
            d.threshold_alert_sent = threshold_alert_sent
        if heads_up_sent is not None:
            d.heads_up_sent = heads_up_sent
        if heads_up_enabled is not None:
            d.heads_up_enabled = heads_up_enabled
        if heads_up_percent is not None:
            d.heads_up_percent = heads_up_percent
        if last_reminder_at is not None:
            d.last_reminder_at = _iso(last_reminder_at)
        if last_alert_at is not None:
            d.last_alert_at = _iso(last_alert_at)
        if last_alert_label is not None:
            d.last_alert_label = last_alert_label

    def append_history(
        self,
        installed_at: datetime,
        total_hours: float,
        recorded_at: datetime,
    ) -> None:
        hist = self.data.filter_history or []
        hist.append(
            {
                "filter_installed_at": _iso(installed_at),
                "total_hours": total_hours,
                "recorded_at": _iso(recorded_at),
            }
        )
        self.data.filter_history = hist

    def reset_alert_state(self) -> None:
        self.update_from_service(
            threshold_alert_sent=False,
            heads_up_sent=False,
            last_reminder_at=None,
        )