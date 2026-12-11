"""Validate number entity input."""

from __future__ import annotations

from homeassistant.exceptions import ServiceValidationError

from .const import DEFAULT_UNLOGGED_MAX_HOURS, DOMAIN

WHOLE_NUMBER_EPSILON = 1e-6


def parse_whole_number(
    value: float,
    *,
    min_val: int,
    max_val: int,
    translation_key: str,
) -> int:
    """Reject non-integer values; return validated whole number."""
    nearest = round(value)
    if abs(value - nearest) > WHOLE_NUMBER_EPSILON:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key=translation_key,
            translation_placeholders={
                "min": str(min_val),
                "max": str(max_val),
            },
        )
    if nearest < min_val or nearest > max_val:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="out_of_range_whole_number",
            translation_placeholders={
                "min": str(min_val),
                "max": str(max_val),
            },
        )
    return nearest


def normalize_threshold_hours(value: float) -> float:
    return float(max(1, round(value)))


def normalize_unlogged_hours(value: float) -> float:
    return float(max(0, min(DEFAULT_UNLOGGED_MAX_HOURS, round(value))))