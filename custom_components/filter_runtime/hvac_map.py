"""Map Home Assistant climate ``hvac_action`` to fan-runtime samples.

HomeKit Device integration (ecobee) exposes ``hvac_action`` on ``climate.*``
entities. Values follow HA's ``HVACAction`` enum.

**Blowing (counts toward filter runtime):** ``heating``, ``cooling``, ``fan``,
and optionally ``drying`` / ``defrosting`` if your climate reports them while
the blower runs.

**Not blowing:** ``idle``, ``off``, ``unknown``, ``unavailable``, or missing.

**Heating (post-heat overrun):** ``heating`` only. A run that includes any
``heating`` sample gets ``post_heat_overrun_minutes`` added when the fan stops.

If HomeKit later exposes a dedicated Current Fan State characteristic as its
own entity, this module can prefer that sensor when configured (future option).
"""

from __future__ import annotations

from homeassistant.components.climate import HVACAction
from homeassistant.core import State

from .const import HVAC_ACTION_HEATING, HVAC_ACTIONS_BLOWING
from .runtime import FanSample


def hvac_action_from_state(state: State) -> str | None:
    """Return normalized hvac_action string from a climate state."""
    action = state.attributes.get("hvac_action")
    if action is None:
        return None
    if isinstance(action, HVACAction):
        return action.value
    return str(action).lower()


def fan_sample_from_state(state: State, at) -> FanSample:
    """Build a FanSample from the current climate entity state."""
    action = hvac_action_from_state(state)
    blowing = action in HVAC_ACTIONS_BLOWING if action else False
    heating = action == HVAC_ACTION_HEATING
    return FanSample(at=at, blowing=blowing, heating=heating)


def fan_state_label(state: State) -> str:
    """Human-readable current fan / HVAC activity."""
    action = hvac_action_from_state(state)
    if action is None:
        return "unknown"
    return action