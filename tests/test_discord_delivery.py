"""Coordinator Discord delivery (test alert and threshold alert)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filter_runtime import DOMAIN


SECRET_HOOK = "https://discord.example/webhooks/secret-token-abc"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_send_test_alert_calls_async_post_discord(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_discord_test",
        unique_id="climate.fake_ecobee_discord",
        data={"climate_entity": "climate.fake_ecobee_discord"},
        options={
            "discord_webhook_url": SECRET_HOOK,
            "notify_service": "",
            "discord_enabled": True,
            "ha_notify_enabled": False,
            "heads_up_percent": 90,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_ecobee_discord", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]

    with patch(
        "custom_components.filter_runtime.coordinator.async_post_discord",
        new=AsyncMock(),
    ) as mock_discord:
        await coordinator.async_send_test_alert()
        mock_discord.assert_awaited_once()
        _hass, title, body = mock_discord.await_args.args
        assert _hass is hass
        assert title.startswith("TEST: Furnace Filter at ")
        assert mock_discord.await_args.kwargs["webhook_url"] == SECRET_HOOK


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_threshold_alert_uses_async_post_discord(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_discord_threshold",
        unique_id="climate.fake_ecobee_thresh",
        data={"climate_entity": "climate.fake_ecobee_thresh"},
        options={
            "discord_webhook_url": SECRET_HOOK,
            "notify_service": "",
            "discord_enabled": True,
            "ha_notify_enabled": False,
            "heads_up_percent": 90,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_ecobee_thresh", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]

    with patch(
        "custom_components.filter_runtime.coordinator.async_post_discord",
        new=AsyncMock(),
    ) as mock_discord:
        await coordinator._deliver_to_channels(
            "Change Furnace Filter",
            "Filter has been in use for 410.0 blower hours (10.0 hours past threshold). "
            "Last changed on 01-01-2026.",
        )
        mock_discord.assert_awaited_once()
        assert mock_discord.await_args.kwargs["webhook_url"] == SECRET_HOOK


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_discord_failure_never_logs_webhook_url(hass, caplog) -> None:
    import logging

    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="filter_runtime_discord_nolog",
        unique_id="climate.fake_ecobee_nolog",
        data={"climate_entity": "climate.fake_ecobee_nolog"},
        options={
            "discord_webhook_url": SECRET_HOOK,
            "notify_service": "",
            "discord_enabled": True,
            "ha_notify_enabled": False,
            "heads_up_percent": 90,
            "reminder_hours": 24,
        },
        title="Filter Runtime",
    )
    entry.add_to_hass(hass)
    hass.states.async_set("climate.fake_ecobee_nolog", "heat", {"hvac_action": "idle"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]

    with caplog.at_level(logging.ERROR):
        with patch(
            "custom_components.filter_runtime.coordinator.async_post_discord",
            new=AsyncMock(side_effect=RuntimeError("Discord webhook HTTP 403: Forbidden")),
        ):
            await coordinator.async_send_test_alert()

    assert "secret-token" not in caplog.text
    assert SECRET_HOOK not in caplog.text