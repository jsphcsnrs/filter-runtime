"""Discord notification tests (ported from hvac-runtime-monitor)."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.filter_runtime.const import USER_AGENT
from custom_components.filter_runtime.notify import async_post_discord, build_discord_payload


def test_build_discord_payload() -> None:
    data = json.loads(build_discord_payload("Title", "Body line").decode())
    assert data["embeds"][0]["title"] == "Title"
    assert data["embeds"][0]["description"] == "Body line"


def _mock_session_post(*, status: int = 204, reason: str = "No Content", text: str = ""):
    """Build an async context manager mimicking aiohttp session.post()."""

    response = MagicMock()
    response.status = status
    response.reason = reason
    response.text = AsyncMock(return_value=text)

    @asynccontextmanager
    async def post_cm(*_args, **kwargs):
        yield response

    session = MagicMock()
    session.post = post_cm
    return session, post_cm


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_async_post_discord(hass) -> None:
    session, _ = _mock_session_post()
    captured: dict = {}

    @asynccontextmanager
    async def recording_post(url, *args, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        response = MagicMock()
        response.status = 204
        response.reason = "No Content"
        yield response

    session.post = recording_post

    with patch(
        "custom_components.filter_runtime.notify.async_get_clientsession",
        return_value=session,
    ):
        await async_post_discord(
            hass, "Hi", "There", webhook_url="https://example.com/hook"
        )

    assert captured["url"] == "https://example.com/hook"
    assert captured["kwargs"]["headers"]["User-Agent"] == USER_AGENT
    assert USER_AGENT.split()[0] == "filter-runtime/0.2.1"
    assert captured["kwargs"]["headers"]["Content-Type"] == "application/json"
    body = json.loads(captured["kwargs"]["data"].decode())
    assert body["embeds"][0]["title"] == "Hi"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_async_post_discord_http_error_includes_body(hass) -> None:
    session, _ = _mock_session_post(
        status=403,
        reason="Forbidden",
        text="<!DOCTYPE html>error 1010",
    )

    @asynccontextmanager
    async def error_post(*_args, **_kwargs):
        response = MagicMock()
        response.status = 403
        response.reason = "Forbidden"
        response.text = AsyncMock(return_value="<!DOCTYPE html>error 1010")
        yield response

    session.post = error_post

    with patch(
        "custom_components.filter_runtime.notify.async_get_clientsession",
        return_value=session,
    ):
        with pytest.raises(RuntimeError, match=r"403: Forbidden — .*1010"):
            await async_post_discord(
                hass, "Hi", "There", webhook_url="https://example.com/hook"
            )
