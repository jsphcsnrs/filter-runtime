"""Alert message template tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from custom_components.filter_runtime.alerts import (
    build_heads_up_message,
    build_heads_up_title,
    build_overdue_message,
    build_test_message,
    build_test_title,
    format_last_changed_date,
    heads_up_display_percents,
)


def test_heads_up_display_percents_sum_to_100() -> None:
    used, remaining = heads_up_display_percents(360.4, 400.0)
    assert used == 90
    assert remaining == 10
    assert used + remaining == 100


def test_build_heads_up_title_uses_calculated_remaining() -> None:
    assert build_heads_up_title(360.4, 400.0) == "Furnace Filter at 10%"
    assert build_heads_up_title(0.0, 400.0) == "Furnace Filter at 100%"


def test_build_heads_up_message_matches_title_percent() -> None:
    body = build_heads_up_message(360.4, 400.0, "03-15-2026")
    assert body == (
        "Filter has been in use for 360.4 blower hours "
        "(90% of threshold). "
        "Last changed on 03-15-2026."
    )
    used, remaining = heads_up_display_percents(360.4, 400.0)
    assert f"{used}% of threshold" in body
    assert build_heads_up_title(360.4, 400.0) == f"Furnace Filter at {remaining}%"


def test_build_overdue_with_overage_one_hour_or_more() -> None:
    body = build_overdue_message(405.25, 400.0, "03-15-2026")
    assert body == (
        "Filter has been in use for 405.2 blower hours "
        "(5.2 hours past threshold). "
        "Last changed on 03-15-2026."
    )


def test_build_test_title_and_message() -> None:
    assert build_test_title(12.3, 400.0) == "TEST: Furnace Filter at 97%"
    body = build_test_message(12.3, 400.0, "11-19-2026")
    assert "3% of threshold" in body
    assert "test notification" in body.lower()


@pytest.mark.usefixtures("enable_custom_integrations")
def test_format_last_changed_date_uses_local(hass) -> None:
    hass.config.time_zone = "America/New_York"
    utc = datetime(2026, 3, 16, 3, 30, tzinfo=timezone.utc)
    assert format_last_changed_date(hass, utc) == "03-15-2026"