"""
settings.py — 所有配置集中管理
从 .env 文件加载，提供默认值
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env
load_dotenv(Path(__file__).parent.parent / ".env")


def _get(key: str, default: str = "") -> str:
    return os.getenv(key, default)


# ── LLM ──────────────────────────────────────────────
LLM_PROVIDER = _get("LLM_PROVIDER", "openai")
LLM_MODEL = _get("LLM_MODEL", "gpt-4o-mini")
OPENAI_API_KEY = _get("OPENAI_API_KEY")
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")

# ── Telegram ─────────────────────────────────────────
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID")

# ── Twitter ──────────────────────────────────────────
TWITTER_USERNAME = _get("TWITTER_USERNAME")
TWITTER_PASSWORD = _get("TWITTER_PASSWORD")
TWITTER_EMAIL = _get("TWITTER_EMAIL")

# ── Coinbase / Wallet ────────────────────────────────
CDP_API_KEY_NAME = _get("CDP_API_KEY_NAME")
CDP_API_KEY_PRIVATE_KEY = _get("CDP_API_KEY_PRIVATE_KEY")
CDP_NETWORK_ID = _get("CDP_NETWORK_ID", "base-sepolia")

# ── Data Sources ─────────────────────────────────────
ALCHEMY_API_KEY = _get("ALCHEMY_API_KEY")
ALCHEMY_WS_URL = _get("ALCHEMY_WS_URL")

# ── Agent Behavior ───────────────────────────────────
THINK_INTERVAL = int(_get("THINK_INTERVAL_SECONDS", "300"))
MAX_CONCURRENT_TASKS = int(_get("MAX_CONCURRENT_TASKS", "3"))
LOG_LEVEL = _get("LOG_LEVEL", "INFO")

# ── Paths ────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent
DB_PATH = PROJECT_ROOT / "agent_memory.db"
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

# ── Risk Limits（硬编码，不从环境变量读取，防止被意外修改） ──
RISK_MAX_SINGLE_TRADE_USD = 50
RISK_MAX_DAILY_SPEND_USD = 200
RISK_MAX_DAILY_LOSS_USD = 50
RISK_MIN_BALANCE_USD = 50
RISK_MAX_CONSECUTIVE_LOSSES = 3
