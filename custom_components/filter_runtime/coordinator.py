"""Climate state listener and runtime engine."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from homeassistant.components.persistent_notification import DOMAIN as PERSISTENT_NOTIFICATION_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, HomeAssistantError, State, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    ALERT_CHECK_INTERVAL_SECONDS,
    CONF_CLIMATE_ENTITY,
    CONF_DISCORD_ENABLED,
    CONF_DISCORD_WEBHOOK,
    CONF_HA_NOTIFY_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_REMINDER_HOURS,
    DOMAIN,
)
from .alerts import (
    TITLE_OVERDUE,
    build_heads_up_message,
    build_heads_up_title,
    build_overdue_message,
    build_test_message,
    build_test_title,
    format_last_changed_date,
)
from .hvac_map import fan_sample_from_state, fan_state_label
from .notify import async_post_discord, async_send_ha_notify
from .run_log import total_runtime_seconds
from .runtime import AlertState, RuntimeAccumulator, should_send_heads_up, should_send_threshold_alert
from .store import RuntimeStorage
from .time_format import format_filter_installed

_LOGGER = logging.getLogger(__name__)

class FilterRuntimeCoordinator(DataUpdateCoordinator[dict]):
    """Tracks fan runtime from a climate entity."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, storage: RuntimeStorage) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN)
        self.entry = entry
        self.storage = storage
        self.accumulator = RuntimeAccumulator(
            post_heat_overrun_seconds=storage.data.post_heat_overrun_minutes * 60.0,
        )
        self.alert = AlertState()
        self._unsub: CALLBACK_TYPE | None = None
        self._unsub_interval: CALLBACK_TYPE | None = None
        self._sync_from_storage()
        self._bootstrap_after_restart()

    def filter_installed_datetime(self) -> datetime:
        """Filter install instant in UTC (for entities)."""
        return self.storage.data.filter_installed()

    def _sync_from_storage(self) -> None:
        d = self.storage.data
        self.accumulator.accumulated_seconds = 0.0
        self.accumulator.post_heat_overrun_seconds = d.post_heat_overrun_minutes * 60.0
        self.alert = AlertState(
            threshold_alert_sent=d.threshold_alert_sent,
            heads_up_sent=d.heads_up_sent,
            last_reminder_at=d.last_reminder(),
        )
        started = d.open_run_started()
        if started is not None:
            self.accumulator.restore_open_run(started, d.open_run_included_heat)

    def _record_closed_interval(
        self, interval: tuple[datetime, datetime, float, bool]
    ) -> None:
        start, end, seconds, had_heat = interval
        self.storage.append_blower_run(start, end, seconds, had_heat)

    def _bootstrap_after_restart(self) -> None:
        """Close orphan open run at last_seen time (as the tray app does)."""
        d = self.storage.data
        end = d.last_seen() or datetime.now(timezone.utc)
        if d.open_run_started() is not None:
            self.accumulator.restore_open_run(
                d.open_run_started(),  # type: ignore[arg-type]
                d.open_run_included_heat,
            )
            interval = self.accumulator.close_open_run(end)
            if interval:
                self._record_closed_interval(interval)
                _LOGGER.info(
                    "Closed orphan run on startup: %.1f s (heat=%s)",
                    interval[2],
                    interval[3],
                )
            self._persist(end)

    def _total_runtime_hours(self, now: datetime) -> tuple[float, bool]:
        d = self.storage.data
        total_sec, history_covers = total_runtime_seconds(
            runs=d.blower_runs,
            install_at=d.filter_installed(),
            post_heat_overrun_seconds=d.post_heat_overrun_minutes * 60.0,
            unlogged_hours=d.unlogged_runtime_hours,
            open_started_at=self.accumulator.run_started_at,
            fan_on=self.accumulator.fan_on,
            now=now,
        )
        return total_sec / 3600.0, history_covers

    @callback
    def async_setup_listener(self) -> None:
        climate_id = self.entry.data[CONF_CLIMATE_ENTITY]

        @callback
        def _on_change(event) -> None:
            new_state: State | None = event.data.get("new_state")
            if new_state is None or new_state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                return
            old_state: State | None = event.data.get("old_state")
            if old_state and old_state.state == new_state.state:
                same_action = old_state.attributes.get("hvac_action") == new_state.attributes.get(
                    "hvac_action"
                )
                if same_action:
                    return
            self._handle_state(new_state)

        self._unsub = async_track_state_change_event(
            self.hass, [climate_id], _on_change
        )

        @callback
        def _on_interval(_now: datetime) -> None:
            now = datetime.now(timezone.utc)
            state = self.hass.states.get(climate_id)
            if state:
                self.async_set_updated_data(self._public_state(state, now))
            self._schedule_alert_check(now)

        self._unsub_interval = async_track_time_interval(
            self.hass,
            _on_interval,
            timedelta(seconds=ALERT_CHECK_INTERVAL_SECONDS),
        )

        state = self.hass.states.get(climate_id)
        if state:
            self._handle_state(state)

    def _handle_state(self, state: State) -> None:
        now = datetime.now(timezone.utc)
        sample = fan_sample_from_state(state, now)
        for interval in self.accumulator.apply_sample(sample):
            self._record_closed_interval(interval)
        self._persist(now)
        self._schedule_alert_check(now)
        self.async_set_updated_data(self._public_state(state, now))

    def _schedule_alert_check(self, now: datetime) -> None:
        self.hass.async_create_task(self._async_maybe_alert(now))

    def _persist(self, last_seen: datetime, *, clear_open: bool = False) -> None:
        common = dict(
            last_seen_at=last_seen,
            threshold_alert_sent=self.alert.threshold_alert_sent,
            heads_up_sent=self.alert.heads_up_sent,
            last_reminder_at=self.alert.last_reminder_at,
        )
        if clear_open:
            self.storage.update_from_service(**common, clear_open=True)
        else:
            snap = self.accumulator.snapshot_open_run()
            if snap:
                open_start, open_heat = snap
                self.storage.update_from_service(
                    **common,
                    open_run_started_at=open_start,
                    open_run_included_heat=open_heat,
                )
            else:
                # No in-memory open run: clear any stale open_run_* left in storage
                # (async_shutdown uses clear_open=True; normal run end must too).
                self.storage.update_from_service(**common, clear_open=True)
        self.hass.async_create_task(self.storage.async_save())

    async def async_shutdown(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None
        if self._unsub_interval:
            self._unsub_interval()
            self._unsub_interval = None
        now = datetime.now(timezone.utc)
        interval = self.accumulator.close_open_run(now)
        if interval:
            self._record_closed_interval(interval)
            _LOGGER.debug("Closed open run on shutdown: %.1f s", interval[2])
        self._persist(now, clear_open=True)
        await self.storage.async_save()

    def _public_state(self, climate_state: State | None, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        d = self.storage.data
        th = d.threshold_hours
        hours, history_covers = self._total_runtime_hours(now)
        pct = 100.0 * hours / th if th > 0 else 0.0
        install = d.filter_installed()
        return {
            "runtime_hours": round(hours, 2),
            "percent_used": round(pct, 1),
            "filter_installed_at": install,
            "filter_installed_at_local": format_filter_installed(self.hass, install),
            "unlogged_runtime_hours": d.unlogged_runtime_hours,
            "history_covers_install": history_covers,
            "fan_state": fan_state_label(climate_state) if climate_state else "unknown",
            "threshold_hours": th,
            "post_heat_overrun_minutes": d.post_heat_overrun_minutes,
            "heads_up_enabled": d.heads_up_enabled,
            "heads_up_percent": d.heads_up_percent,
            "fan_on": self.accumulator.fan_on,
        }

    async def _async_maybe_alert(self, now: datetime) -> None:
        opt = self.entry.options
        th = self.storage.data.threshold_hours
        hours, _history_covers = self._total_runtime_hours(now)
        d = self.storage.data
        heads_up_pct = float(d.heads_up_percent)
        reminder_h = float(opt.get(CONF_REMINDER_HOURS, 24))
        last_changed = format_last_changed_date(
            self.hass, self.storage.data.filter_installed()
        )

        if should_send_heads_up(
            hours, th, heads_up_pct, self.alert, enabled=d.heads_up_enabled
        ):
            body = build_heads_up_message(hours, th, last_changed)
            delivered, failures = await self._deliver_to_channels(
                build_heads_up_title(hours, th),
                body,
            )
            if failures:
                await self._notify_delivery_failures(failures, "heads-up alert")
            if delivered:
                self.alert.heads_up_sent = True
                self._persist(now)

        if should_send_threshold_alert(hours, th, self.alert, now, reminder_h):
            body = build_overdue_message(hours, th, last_changed)
            delivered, failures = await self._deliver_to_channels(
                TITLE_OVERDUE,
                body,
            )
            if failures:
                await self._notify_delivery_failures(failures, "threshold alert")
            if delivered:
                self.alert.threshold_alert_sent = True
                self.alert.last_reminder_at = now
                self._persist(now)

    async def _deliver_to_channels(self, title: str, body: str) -> tuple[bool, list[str]]:
        opt = self.entry.options
        failures: list[str] = []
        successes = 0

        if opt.get(CONF_DISCORD_ENABLED):
            webhook = (opt.get(CONF_DISCORD_WEBHOOK) or "").strip()
            if not webhook:
                failures.append("Discord: enabled but webhook URL is missing")
            else:
                try:
                    await async_post_discord(
                        self.hass, title, body, webhook_url=webhook
                    )
                    successes += 1
                except Exception as err:  # noqa: BLE001
                    msg = f"Discord: {err}"
                    _LOGGER.error("Discord notification failed: %s", err)
                    failures.append(msg)

        if opt.get(CONF_HA_NOTIFY_ENABLED):
            service = (opt.get(CONF_NOTIFY_SERVICE) or "").strip()
            if not service:
                failures.append("Home Assistant notify: enabled but no notify service selected")
            else:
                try:
                    await async_send_ha_notify(self.hass, service, title, body)
                    successes += 1
                except Exception as err:  # noqa: BLE001
                    msg = f"Home Assistant notify ({service}): {err}"
                    _LOGGER.error("HA notify failed: %s", err)
                    failures.append(msg)

        if not opt.get(CONF_DISCORD_ENABLED) and not opt.get(CONF_HA_NOTIFY_ENABLED):
            failures.append("No alert channels are enabled (integration options)")

        if successes:
            self.storage.update_from_service(
                last_alert_at=datetime.now(timezone.utc),
                last_alert_label="delivery",
            )
        return successes > 0, failures

    async def _notify_delivery_failures(self, failures: list[str], context: str) -> None:
        if not failures:
            return
        message = "\n".join(failures)
        _LOGGER.error("Filter Runtime %s delivery issues: %s", context, message)
        try:
            await self.hass.services.async_call(
                PERSISTENT_NOTIFICATION_DOMAIN,
                "create",
                {
                    "title": f"Filter Runtime: {context} failed",
                    "message": message,
                    "notification_id": f"{DOMAIN}_alert_{self.entry.entry_id}",
                },
                blocking=False,
            )
        except HomeAssistantError as err:
            _LOGGER.debug("Persistent notification unavailable: %s", err)

    async def async_send_test_alert(self) -> None:
        now = datetime.now(timezone.utc)
        d = self.storage.data
        th = d.threshold_hours
        hours, _history = self._total_runtime_hours(now)
        last_changed = format_last_changed_date(self.hass, d.filter_installed())
        title = build_test_title(hours, th)
        body = build_test_message(hours, th, last_changed)
        delivered, failures = await self._deliver_to_channels(title, body)
        if failures:
            await self._notify_delivery_failures(failures, "test alert")
        if delivered:
            _LOGGER.info("Filter Runtime test alert delivered to at least one channel")
        elif not failures:
            _LOGGER.warning("Filter Runtime test alert: nothing to send (no channels enabled)")

    def _close_open_run_to_log(self, now: datetime) -> None:
        interval = self.accumulator.close_open_run(now)
        if interval:
            self._record_closed_interval(interval)
        self._persist(now)

    def _reset_alerts(self) -> None:
        self.alert = AlertState()
        self.storage.reset_alert_state()

    async def async_set_filter_installed_now(self) -> float:
        """Button: new filter installed now; clears unlogged offset."""
        now = datetime.now(timezone.utc)
        previous_hours, _ = self._total_runtime_hours(now)
        self._close_open_run_to_log(now)
        previous_install = self.storage.data.filter_installed()
        self.storage.append_history(previous_install, previous_hours, now)
        self.storage.update_from_service(
            filter_installed_at=now,
            unlogged_runtime_hours=0.0,
            clear_open=True,
            last_seen_at=now,
            last_alert_at=None,
            last_alert_label=None,
        )
        self.accumulator.fan_on = False
        self.accumulator.run_started_at = None
        self.accumulator.run_included_heat = False
        self._reset_alerts()
        await self.storage.async_save()
        climate_id = self.entry.data[CONF_CLIMATE_ENTITY]
        state = self.hass.states.get(climate_id)
        self.async_set_updated_data(self._public_state(state, now))
        _LOGGER.info(
            "Filter installed time set to now; previous period %.2f h",
            previous_hours,
        )
        return previous_hours

    async def async_set_filter_installed_at(self, value: datetime) -> None:
        """Datetime picker: source of truth for the current filter period."""
        now = datetime.now(timezone.utc)
        new_install = dt_util.as_utc(value)
        previous_install = self.storage.data.filter_installed()
        self._close_open_run_to_log(now)

        if new_install < previous_install:
            self.storage.update_from_service(unlogged_runtime_hours=0.0)
            _LOGGER.info(
                "Install time moved earlier; unlogged runtime reset (history now covers this period)"
            )
        self.storage.update_from_service(
            filter_installed_at=new_install,
            last_seen_at=now,
        )
        self._reset_alerts()
        await self.storage.async_save()

        hours, covers = self._total_runtime_hours(now)
        if not covers:
            _LOGGER.warning(
                "Filter install set to %s but oldest logged run is after that; "
                "runtime counts logged runs since install plus unlogged hours (%.2f h).",
                format_filter_installed(self.hass, new_install),
                self.storage.data.unlogged_runtime_hours,
            )
        else:
            _LOGGER.info(
                "Filter install time set to %s; runtime since install %.2f h",
                format_filter_installed(self.hass, new_install),
                hours,
            )

        climate_id = self.entry.data[CONF_CLIMATE_ENTITY]
        state = self.hass.states.get(climate_id)
        self.async_set_updated_data(self._public_state(state, now))
        self._schedule_alert_check(now)

    async def async_set_unlogged_runtime(self, hours: float) -> None:
        self.storage.update_from_service(unlogged_runtime_hours=float(hours))
        await self.storage.async_save()
        self.async_update_listeners()
        now = datetime.now(timezone.utc)
        self._schedule_alert_check(now)

    async def async_set_threshold(self, hours: float) -> None:
        self.storage.update_from_service(threshold_hours=hours)
        await self.storage.async_save()
        self.async_update_listeners()
        now = datetime.now(timezone.utc)
        climate_id = self.entry.data[CONF_CLIMATE_ENTITY]
        state = self.hass.states.get(climate_id)
        self.async_set_updated_data(self._public_state(state, now))
        self._schedule_alert_check(now)

    async def async_set_overrun(self, minutes: float) -> None:
        self.storage.update_from_service(post_heat_overrun_minutes=minutes)
        self.accumulator.post_heat_overrun_seconds = minutes * 60.0
        await self.storage.async_save()
        self.async_update_listeners()

    async def async_migrate_heads_up_from_options(self) -> None:
        """Move heads_up_percent from config entry options into storage (one-time)."""
        from .const import CONF_HEADS_UP_PERCENT

        if CONF_HEADS_UP_PERCENT not in self.entry.options:
            return
        pct = float(self.entry.options[CONF_HEADS_UP_PERCENT])
        self.storage.update_from_service(heads_up_percent=pct)
        await self.storage.async_save()
        new_options = {
            k: v for k, v in self.entry.options.items() if k != CONF_HEADS_UP_PERCENT
        }
        self.hass.config_entries.async_update_entry(self.entry, options=new_options)

    async def async_set_heads_up_enabled(self, enabled: bool) -> None:
        self.storage.update_from_service(heads_up_enabled=enabled)
        await self.storage.async_save()
        self.async_update_listeners()
        now = datetime.now(timezone.utc)
        climate_id = self.entry.data[CONF_CLIMATE_ENTITY]
        state = self.hass.states.get(climate_id)
        self.async_set_updated_data(self._public_state(state, now))
        self._schedule_alert_check(now)

    async def async_set_heads_up_percent(self, percent: float) -> None:
        percent = float(percent)
        self.storage.update_from_service(heads_up_percent=percent)
        now = datetime.now(timezone.utc)
        th = self.storage.data.threshold_hours
        hours, _ = self._total_runtime_hours(now)
        if hours < th * (percent / 100.0):
            self.alert.heads_up_sent = False
            self.storage.update_from_service(heads_up_sent=False)
        await self.storage.async_save()
        self.async_update_listeners()
        climate_id = self.entry.data[CONF_CLIMATE_ENTITY]
        state = self.hass.states.get(climate_id)
        self.async_set_updated_data(self._public_state(state, now))
        self._schedule_alert_check(now)

    async def async_import_period(self, imported) -> None:
        """Apply tray-app SQLite import."""
        now = datetime.now(timezone.utc)
        unlogged = imported.accumulated_seconds / 3600.0
        if imported.blower_runs:
            unlogged = 0.0
        self.storage.replace_blower_runs(imported.blower_runs)
        self.alert = AlertState(
            threshold_alert_sent=imported.threshold_alert_sent,
            heads_up_sent=imported.heads_up_sent,
            last_reminder_at=imported.last_reminder_at,
        )
        self.accumulator.fan_on = False
        self.accumulator.run_started_at = None
        self.accumulator.run_included_heat = False
        if imported.open_run_started_at:
            self.accumulator.restore_open_run(
                imported.open_run_started_at, imported.open_run_included_heat
            )
        self.storage.update_from_service(
            filter_installed_at=imported.filter_installed_at,
            unlogged_runtime_hours=unlogged,
            open_run_started_at=imported.open_run_started_at,
            open_run_included_heat=imported.open_run_included_heat,
            last_seen_at=imported.last_seen_at or now,
            threshold_alert_sent=imported.threshold_alert_sent,
            heads_up_sent=imported.heads_up_sent,
            last_reminder_at=imported.last_reminder_at,
        )
        await self.storage.async_save()
        self._bootstrap_after_restart()