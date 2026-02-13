"""
alerts.py — Telegram 告警插件

Agent 通过这个插件向创造者发送实时通知。
"""

import aiohttp
from config import settings


EMOJI = {
    "info": "ℹ️",
    "profit": "💰",
    "warning": "⚠️",
    "error": "🚨",
    "pause": "⏸️",
    "startup": "🚀",
    "report": "📊",
}


class AlertsPlugin:
    def __init__(self):
        self.token = settings.TELEGRAM_BOT_TOKEN
        self.chat_id = settings.TELEGRAM_CHAT_ID
        self.enabled = bool(self.token and self.chat_id)

    async def send(self, message: str, level: str = "info") -> bool:
        if not self.enabled:
            # 没有配置 Telegram，退化为 print
            print(f"[ALERT:{level.upper()}] {message}")
            return True

        emoji = EMOJI.get(level, "📢")
        full = f"{emoji} {message}"

        try:
            async with aiohttp.ClientSession() as session:
                url = f"https://api.telegram.org/bot{self.token}/sendMessage"
                async with session.post(url, json={
                    "chat_id": self.chat_id,
                    "text": full[:4096],  # Telegram 消息限制
                    "parse_mode": "HTML",
                }, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    return resp.status == 200
        except Exception:
            # 告警系统本身的失败不应该影响 Agent
            return False
