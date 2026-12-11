"""Number entity bounds."""

from __future__ import annotations

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.filter_runtime.const import (
    DEFAULT_POST_HEAT_OVERRUN_MINUTES,
    DEFAULT_THRESHOLD_HOURS,
)
from custom_components.filter_runtime.validation import (
    normalize_threshold_hours,
    normalize_unlogged_hours,
    parse_whole_number,
)
from custom_components.filter_runtime.store import normalize_period_payload


def test_defaults_support_production() -> None:
    assert DEFAULT_THRESHOLD_HOURS == 400.0
    assert DEFAULT_POST_HEAT_OVERRUN_MINUTES == 1.5


def test_threshold_entity_attrs_in_source() -> None:
    import inspect

    from custom_components.filter_runtime import number as number_mod

    source = inspect.getsource(number_mod.ThresholdHoursNumber)
    assert "_attr_native_min_value = 1" in source
    assert "_attr_native_step = 1" in source
    unlogged_src = inspect.getsource(number_mod.UnloggedRuntimeNumber)
    assert "_attr_native_step = 1" in unlogged_src


def test_parse_whole_number_rejects_fraction() -> None:
    with pytest.raises(ServiceValidationError):
        parse_whole_number(12.5, min_val=0, max_val=100, translation_key="whole_unlogged_hours")


def test_parse_whole_number_accepts_integer_float() -> None:
    assert parse_whole_number(12.0, min_val=0, max_val=100, translation_key="x") == 12


def test_normalize_period_payload_rounds_fractional_hours() -> None:
    out = normalize_period_payload(
        {"threshold_hours": 10.6, "unlogged_runtime_hours": 3.4}
    )
    assert out["threshold_hours"] == 11.0
    assert out["unlogged_runtime_hours"] == 3.0