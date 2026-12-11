"""Fan runtime accumulation and alert rules (ported from hvac-runtime-monitor)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class FanSample:
    """One observation of fan and HVAC state."""

    at: datetime
    blowing: bool
    heating: bool


@dataclass
class RuntimeAccumulator:
    """Accumulate blower seconds from fan on/off transitions."""

    post_heat_overrun_seconds: float
    accumulated_seconds: float = 0.0
    fan_on: bool = False
    run_started_at: datetime | None = None
    run_included_heat: bool = False
    closed_intervals: list[tuple[datetime, datetime, float, bool]] = field(
        default_factory=list
    )

    def apply_sample(self, sample: FanSample) -> list[tuple[datetime, datetime, float, bool]]:
        """Process one sample; return newly closed intervals (start, end, seconds, had_heat)."""
        at = _utc(sample.at)
        blowing = sample.blowing
        heating = sample.heating
        closed: list[tuple[datetime, datetime, float, bool]] = []

        if blowing and not self.fan_on:
            self.fan_on = True
            self.run_started_at = at
            self.run_included_heat = heating
        elif blowing and self.fan_on:
            if heating:
                self.run_included_heat = True
        elif not blowing and self.fan_on:
            closed.append(self._close_run(at))
        return closed

    def _close_run(self, end_at: datetime) -> tuple[datetime, datetime, float, bool]:
        assert self.run_started_at is not None
        start = self.run_started_at
        duration = (_utc(end_at) - _utc(start)).total_seconds()
        if duration < 0:
            duration = 0.0
        total = duration
        had_heat = self.run_included_heat
        if had_heat:
            total += self.post_heat_overrun_seconds
        self.accumulated_seconds += total
        interval = (start, end_at, total, had_heat)
        self.closed_intervals.append(interval)
        self.fan_on = False
        self.run_started_at = None
        self.run_included_heat = False
        return interval

    def close_open_run(self, end_at: datetime) -> tuple[datetime, datetime, float, bool] | None:
        """Close an in-progress run (shutdown or orphan interval on restart)."""
        if not self.fan_on or self.run_started_at is None:
            return None
        return self._close_run(end_at)

    def snapshot_open_run(self) -> tuple[datetime, bool] | None:
        if not self.fan_on or self.run_started_at is None:
            return None
        return (self.run_started_at, self.run_included_heat)

    def restore_open_run(self, started_at: datetime, included_heat: bool) -> None:
        self.fan_on = True
        self.run_started_at = _utc(started_at)
        self.run_included_heat = included_heat

    def total_hours(self) -> float:
        return self.accumulated_seconds / 3600.0

    def effective_seconds(self, now: datetime) -> float:
        """Closed runs plus the current open blower interval (no post-heat yet)."""
        extra = 0.0
        if self.fan_on and self.run_started_at is not None:
            extra = (_utc(now) - _utc(self.run_started_at)).total_seconds()
            extra = max(0.0, extra)
        return self.accumulated_seconds + extra

    def effective_hours(self, now: datetime) -> float:
        return self.effective_seconds(now) / 3600.0

    def percent_of_threshold(self, threshold_hours: float) -> float:
        if threshold_hours <= 0:
            return 0.0
        return 100.0 * self.total_hours() / threshold_hours

    def effective_percent_of_threshold(
        self, threshold_hours: float, now: datetime
    ) -> float:
        if threshold_hours <= 0:
            return 0.0
        return 100.0 * self.effective_hours(now) / threshold_hours


@dataclass
class AlertState:
    threshold_alert_sent: bool = False
    heads_up_sent: bool = False
    last_reminder_at: datetime | None = None


def should_send_threshold_alert(
    hours: float,
    threshold_hours: float,
    alert: AlertState,
    now: datetime,
    reminder_hours: float,
) -> bool:
    if hours < threshold_hours:
        return False
    if not alert.threshold_alert_sent:
        return True
    if reminder_hours <= 0:
        return False
    if alert.last_reminder_at is None:
        return True
    elapsed = (_utc(now) - _utc(alert.last_reminder_at)).total_seconds() / 3600.0
    return elapsed >= reminder_hours


def should_send_heads_up(
    hours: float,
    threshold_hours: float,
    heads_up_percent: float,
    alert: AlertState,
    *,
    enabled: bool = True,
) -> bool:
    if not enabled or heads_up_percent <= 0 or alert.heads_up_sent:
        return False
    if threshold_hours <= 0:
        return False
    return (
        hours >= threshold_hours * (heads_up_percent / 100.0)
        and hours < threshold_hours
    )


def apply_event_stream(
    accumulator: RuntimeAccumulator,
    events: list[FanSample],
) -> None:
    for sample in events:
        accumulator.apply_sample(sample)