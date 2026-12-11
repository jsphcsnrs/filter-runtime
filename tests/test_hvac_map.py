"""Tests for hvac_action mapping."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.core import State

from custom_components.filter_runtime.hvac_map import fan_sample_from_state, fan_state_label


def _climate(action: str | None) -> State:
    attrs = {} if action is None else {"hvac_action": action}
    return State("climate.test_ecobee", "heat", attributes=attrs)


def test_heating_counts_as_blowing_and_heat() -> None:
    now = datetime.now(timezone.utc)
    s = fan_sample_from_state(_climate("heating"), now)
    assert s.blowing is True
    assert s.heating is True


def test_idle_not_blowing() -> None:
    now = datetime.now(timezone.utc)
    s = fan_sample_from_state(_climate("idle"), now)
    assert s.blowing is False
    assert s.heating is False


def test_fan_only_blowing_no_heat() -> None:
    now = datetime.now(timezone.utc)
    s = fan_sample_from_state(_climate("fan"), now)
    assert s.blowing is True
    assert s.heating is False


def test_fan_state_label() -> None:
    assert fan_state_label(_climate("cooling")) == "cooling"