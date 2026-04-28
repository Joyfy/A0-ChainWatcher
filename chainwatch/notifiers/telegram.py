"""Telegram Bot API notifier — sends alerts via simple HTTP POST."""

from __future__ import annotations

import logging
from typing import Optional

import requests

from chainwatch.config import TelegramConfig

log = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org/bot{token}"


class TelegramNotifier:
    """Send messages through the Telegram Bot API."""

    def __init__(self, cfg: TelegramConfig) -> None:
        self.bot_token = cfg.bot_token
        self.chat_id = cfg.chat_id
        self.thread_id = cfg.message_thread_id
        self._base = API_BASE.format(token=self.bot_token)

    @property
    def configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send(self, text: str, parse_mode: str = "HTML") -> bool:
        """Send a message. Returns ``True`` on success."""
        if not self.configured:
            log.warning("Telegram not configured — skipping alert")
            return False

        payload: dict[str, object] = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        if self.thread_id is not None:
            payload["message_thread_id"] = self.thread_id

        try:
            resp = requests.post(
                f"{self._base}/sendMessage",
                json=payload,
                timeout=15,
            )
            resp.raise_for_status()
            return True
        except Exception:
            log.exception("Failed to send Telegram message")
            return False

    def send_alert(
        self,
        title: str,
        body: str,
        chain: Optional[str] = None,
        link: Optional[str] = None,
    ) -> bool:
        """Format and send a structured alert."""
        parts = [f"<b>{_escape(title)}</b>"]
        if chain:
            parts.append(f"Chain: <code>{_escape(chain)}</code>")
        parts.append(_escape(body))
        if link:
            parts.append(f'<a href="{link}">View</a>')
        return self.send("\n".join(parts))


def _escape(text: str) -> str:
    """Minimal HTML-escape for Telegram."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
