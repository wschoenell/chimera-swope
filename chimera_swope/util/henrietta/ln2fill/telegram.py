from __future__ import annotations

import logging

from henrietta.ln2fill.config import TelegramConfig

log = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, cfg: TelegramConfig) -> None:
        self._cfg = cfg

    def send(self, text: str) -> bool:
        if not self._cfg.enabled:
            return False
        if not self._cfg.bot_token or not self._cfg.chat_id:
            log.warning("Telegram enabled but bot_token/chat_id missing; skipping")
            return False
        import requests

        url = f"https://api.telegram.org/bot{self._cfg.bot_token}/sendMessage"
        try:
            r = requests.post(
                url,
                json={"chat_id": self._cfg.chat_id, "text": text},
                timeout=5,
            )
            return r.ok
        except Exception as e:
            log.warning("Telegram send failed: %s", e)
            return False
