"""
risk.py — 风控系统

所有规则硬编码，不依赖 LLM 判断。
LLM 可能幻觉，但 if-else 不会。
"""

import time
from datetime import datetime

from config import settings


class RiskController:
    """
    硬编码的风控看门人。
    每笔金融操作必须通过这里的检查。
    """

    def __init__(self):
        # 不可修改的硬限制（从 settings 加载，但 settings 里是常量）
        self.MAX_SINGLE_TRADE = settings.RISK_MAX_SINGLE_TRADE_USD
        self.MAX_DAILY_SPEND = settings.RISK_MAX_DAILY_SPEND_USD
        self.MAX_DAILY_LOSS = settings.RISK_MAX_DAILY_LOSS_USD
        self.MIN_BALANCE = settings.RISK_MIN_BALANCE_USD
        self.MAX_CONSECUTIVE_LOSSES = settings.RISK_MAX_CONSECUTIVE_LOSSES

        # 运行时状态
        self.daily_spend = 0.0
        self.daily_pnl = 0.0
        self.consecutive_losses = 0
        self.is_paused = False
        self.pause_reason = ""
        self.trade_count_today = 0
        self._day_start = self._today_key()

    def _today_key(self) -> str:
        return datetime.now().strftime("%Y-%m-%d")

    def _check_day_rollover(self):
        """检查是否跨天，如果是则重置日计数器"""
        today = self._today_key()
        if today != self._day_start:
            self.daily_spend = 0.0
            self.daily_pnl = 0.0
            self.trade_count_today = 0
            self._day_start = today
            # 注意：不重置 is_paused，需要人工恢复

    def pre_trade_check(self, trade: dict) -> tuple[bool, str]:
        """
        交易前检查。

        trade: {"amount": float, "token": str, ...}
        返回: (是否允许, 原因)
        """
        self._check_day_rollover()

        amount = float(trade.get("amount", 0))

        if self.is_paused:
            return False, f"交易已暂停: {self.pause_reason}"

        if amount > self.MAX_SINGLE_TRADE:
            return False, (
                f"单笔 ${amount:.0f} 超限 ${self.MAX_SINGLE_TRADE}"
            )

        if self.daily_spend + amount > self.MAX_DAILY_SPEND:
            return False, (
                f"日支出将达 ${self.daily_spend + amount:.0f}，"
                f"超限 ${self.MAX_DAILY_SPEND}"
            )

        if self.daily_pnl < -self.MAX_DAILY_LOSS:
            self.is_paused = True
            self.pause_reason = (
                f"日亏损 ${abs(self.daily_pnl):.0f} 超限 ${self.MAX_DAILY_LOSS}"
            )
            return False, self.pause_reason

        if self.consecutive_losses >= self.MAX_CONSECUTIVE_LOSSES:
            self.is_paused = True
            self.pause_reason = (
                f"连亏 {self.consecutive_losses} 次，已暂停"
            )
            return False, self.pause_reason

        return True, "通过"

    def record_trade(self, amount: float, pnl: float):
        """记录一笔交易结果"""
        self._check_day_rollover()
        self.daily_spend += amount
        self.daily_pnl += pnl
        self.trade_count_today += 1

        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

    def manual_resume(self):
        """人工恢复交易（需要创造者确认）"""
        self.is_paused = False
        self.pause_reason = ""
        self.consecutive_losses = 0

    def get_status(self) -> dict:
        self._check_day_rollover()
        return {
            "is_paused": self.is_paused,
            "pause_reason": self.pause_reason,
            "daily_spend": round(self.daily_spend, 2),
            "daily_pnl": round(self.daily_pnl, 2),
            "consecutive_losses": self.consecutive_losses,
            "trades_today": self.trade_count_today,
            "limits": {
                "max_single": self.MAX_SINGLE_TRADE,
                "max_daily_spend": self.MAX_DAILY_SPEND,
                "max_daily_loss": self.MAX_DAILY_LOSS,
            },
        }
