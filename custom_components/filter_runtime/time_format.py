"""Local time formatting for UI and alerts."""

from __future__ import annotations

from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util


def format_filter_installed(hass: HomeAssistant, install_at: datetime) -> str:
    """Human-readable local date/time for alerts."""
    local = dt_util.as_local(install_at)
    tz_name = hass.config.time_zone or "local"
    return f"{local.strftime('%Y-%m-%d %H:%M')} ({tz_name})"