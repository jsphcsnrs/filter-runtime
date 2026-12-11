"""Discord webhook alerts (custom User-Agent for Cloudflare)."""

from __future__ import annotations

import json
import logging

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import USER_AGENT

_LOGGER = logging.getLogger(__name__)

HTTP_ERROR_BODY_MAX = 500


def build_discord_payload(title: str, body: str) -> bytes:
    payload = {
        "embeds": [
            {
                "title": title,
                "description": body,
            }
        ]
    }
    return json.dumps(payload).encode("utf-8")


async def async_post_discord(
    hass: HomeAssistant,
    title: str,
    body: str,
    *,
    webhook_url: str,
) -> None:
    """POST a Discord embed to a webhook (async, shared HA client session)."""
    session = async_get_clientsession(hass)
    data = build_discord_payload(title, body)
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    timeout = aiohttp.ClientTimeout(total=30)
    async with session.post(
        webhook_url,
        data=data,
        headers=headers,
        timeout=timeout,
    ) as resp:
        if resp.status >= 400:
            detail = (await resp.text()).strip()
            if len(detail) > HTTP_ERROR_BODY_MAX:
                detail = detail[:HTTP_ERROR_BODY_MAX] + "…"
            msg = f"Discord webhook HTTP {resp.status}: {resp.reason}"
            if detail:
                msg = f"{msg} — {detail}"
            raise RuntimeError(msg)


async def async_send_ha_notify(hass: HomeAssistant, notify_service: str, title: str, body: str) -> None:
    """Call a notify.* service."""
    if "." not in notify_service:
        domain, service = "notify", notify_service
    else:
        domain, service = notify_service.split(".", 1)
    await hass.services.async_call(
        domain,
        service,
        {"title": title, "message": body},
        blocking=True,
    )