"""Alert title and message templates (Discord, HA notify, persistent)."""

from __future__ import annotations

from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

TITLE_OVERDUE = "Change Furnace Filter"
TEST_PREFIX = "TEST:"

TEST_DISCLAIMER = "(This is a test notification from Filter Runtime — not a real filter alert.)"


def format_last_changed_date(hass: HomeAssistant, install_at: datetime) -> str:
    """Filter install date in HA local time (MM-DD-YYYY)."""
    local = dt_util.as_local(install_at)
    return local.strftime("%m-%d-%Y")


def heads_up_display_percents(hours: float, threshold_hours: float) -> tuple[int, int]:
    """Whole-number used % and remaining % (sum to 100)."""
    if threshold_hours <= 0:
        return 0, 100
    used = int(round(100.0 * hours / threshold_hours))
    used = max(0, used)
    remaining = max(0, 100 - used)
    return used, remaining


def build_heads_up_title(hours: float, threshold_hours: float) -> str:
    _used, remaining = heads_up_display_percents(hours, threshold_hours)
    return f"Furnace Filter at {remaining}%"


def build_test_title(hours: float, threshold_hours: float) -> str:
    return f"{TEST_PREFIX} {build_heads_up_title(hours, threshold_hours)}"


def build_heads_up_message(
    hours: float,
    threshold_hours: float,
    last_changed: str,
) -> str:
    used, _remaining = heads_up_display_percents(hours, threshold_hours)
    return (
        f"Filter has been in use for {hours:.1f} blower hours "
        f"({used}% of threshold). "
        f"Last changed on {last_changed}."
    )


def build_overdue_message(
    hours: float,
    threshold_hours: float,
    last_changed: str,
) -> str:
    overage = hours - threshold_hours
    base = f"Filter has been in use for {hours:.1f} blower hours"
    if overage >= 1.0:
        base += f" ({overage:.1f} hours past threshold)"
    return f"{base}. Last changed on {last_changed}."


def build_test_message(
    hours: float,
    threshold_hours: float,
    last_changed: str,
) -> str:
    return f"{build_heads_up_message(hours, threshold_hours, last_changed)}\n{TEST_DISCLAIMER}"