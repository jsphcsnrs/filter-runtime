"""Heads-up switch/number entities and alert gating."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filter_runtime import DOMAIN
from custom_components.filter_runtime.runtime import AlertState, should_send_heads_up


def test_should_send_heads_up_respects_enabled_flag() -> None:
    assert should_send_heads_up(360.0, 400.0, 90.0, AlertState(), enabled=True)
    assert not should_send_heads_up(360.0, 400.0, 90.0, AlertState(), enabled=False)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_heads_up_percent_change_rearms(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_heads_up_rearm",
        unique_id="climate.fake_ecobee_rearm",
        data={"climate_entity": "climate.fake_ecobee_rearm"},
        options={
            "discord_webhook_url": "",
            "notify_service": "",
            "discord_enabled": False,
            "ha_notify_enabled": False,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_ecobee_rearm", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator.alert.heads_up_sent = True
    coordinator.storage.update_from_service(heads_up_sent=True, heads_up_percent=90.0)

    await coordinator.async_set_heads_up_percent(95.0)
    assert coordinator.alert.heads_up_sent is False
    assert coordinator.storage.data.heads_up_sent is False


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_heads_up_disabled_skips_delivery(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_heads_up_off",
        unique_id="climate.fake_ecobee_huoff",
        data={"climate_entity": "climate.fake_ecobee_huoff"},
        options={
            "discord_webhook_url": "https://example.com/hook",
            "notify_service": "",
            "discord_enabled": True,
            "ha_notify_enabled": False,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_ecobee_huoff", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator.storage.update_from_service(unlogged_runtime_hours=360.0)
    coordinator.alert.heads_up_sent = False
    await coordinator.async_set_heads_up_enabled(False)

    now = datetime.now(timezone.utc)
    with patch(
        "custom_components.filter_runtime.coordinator.async_post_discord",
        new=AsyncMock(),
    ) as mock_discord:
        await coordinator._async_maybe_alert(now)

    mock_discord.assert_not_awaited()