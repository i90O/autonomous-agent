"""
action.py — Agent 的行动执行器

接收思考引擎产出的决策，路由到对应的插件执行。
所有行动都记录到记忆系统，包括成功和失败。
"""

import time
from datetime import datetime
from typing import Any

from core.memory import Memory


class ActionResult:
    """行动执行结果"""

    def __init__(self, success: bool, data: Any = None,
                 error: str = "", action_type: str = ""):
        self.success = success
        self.data = data or {}
        self.error = error
        self.action_type = action_type
        self.timestamp = time.time()

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "action_type": self.action_type,
            "timestamp": datetime.fromtimestamp(self.timestamp).isoformat(),
        }


class ActionExecutor:
    """
    统一行动执行器。

    每个行动类型对应一个处理方法。
    执行前后自动记录到 Memory。
    """

    def __init__(self, memory: Memory, plugins: dict):
        """
        plugins: {"twitter": TwitterPlugin, "market": MarketDataPlugin, ...}
        """
        self.memory = memory
        self.plugins = plugins

    async def execute(self, decision: dict) -> ActionResult:
        """
        执行一个决策。

        decision: {"action": "POST_TWEET", "params": {...}, "reason": "..."}
        """
        action = decision.get("action", "UNKNOWN")
        params = decision.get("params", {})
        reason = decision.get("reason", "")

        # 路由到对应的处理方法
        handler = self._get_handler(action)
        if not handler:
            result = ActionResult(
                success=False,
                error=f"No handler for action: {action}",
                action_type=action,
            )
        else:
            try:
                result = await handler(params)
                result.action_type = action
            except Exception as e:
                result = ActionResult(
                    success=False,
                    error=str(e),
                    action_type=action,
                )

        # 记录行动结果
        self.memory.remember("actions", {
            "action": action,
            "params": params,
            "reason": reason,
            "result": result.to_dict(),
        })

        return result

    def _get_handler(self, action: str):
        """根据行动类型返回处理函数"""
        handlers = {
            "POST_TWEET": self._post_tweet,
            "REPLY_TWEET": self._reply_tweet,
            "RESEARCH": self._research,
            "CHECK_YIELDS": self._check_yields,
            "ANALYZE_MARKET": self._analyze_market,
            "SEND_ALERT": self._send_alert,
            "UPDATE_GOALS": self._update_goals,
            "DEPOSIT": self._deposit,
            "WITHDRAW": self._withdraw,
            "GENERATE_REPORT": self._generate_report,
            "DO_NOTHING": self._do_nothing,
        }
        return handlers.get(action)

    # ── 行动实现 ──────────────────────────────────────

    async def _post_tweet(self, params: dict) -> ActionResult:
        twitter = self.plugins.get("twitter")
        if not twitter:
            return ActionResult(False, error="Twitter plugin not configured")

        content = params.get("content", "")
        if not content:
            # 如果没有具体内容，让 market_data 插件生成
            market = self.plugins.get("market")
            if market:
                data = await market.get_summary()
                content = data.get("tweet_text", "")

        if not content:
            return ActionResult(False, error="No content to tweet")

        result = await twitter.post_tweet(content)
        if result.get("success"):
            self.memory.set_state("last_tweet_time", time.time())
            self.memory.remember("tweets_sent", {
                "content": content[:280],
                "timestamp": datetime.now().isoformat(),
            })
        return ActionResult(
            success=result.get("success", False),
            data=result,
        )

    async def _reply_tweet(self, params: dict) -> ActionResult:
        twitter = self.plugins.get("twitter")
        if not twitter:
            return ActionResult(False, error="Twitter plugin not configured")
        reply_to = params.get("tweet_id", "")
        content = params.get("content", "")
        result = await twitter.reply(reply_to, content)
        return ActionResult(success=result.get("success", False), data=result)

    async def _research(self, params: dict) -> ActionResult:
        """使用浏览器研究某个话题"""
        # Browser Use 集成点——当前用 API 替代
        topic = params.get("topic", "crypto market overview")
        market = self.plugins.get("market")
        if market:
            data = await market.research(topic)
            self.memory.remember("research", {
                "topic": topic, "findings": data
            })
            return ActionResult(True, data=data)
        return ActionResult(False, error="Market plugin not configured")

    async def _check_yields(self, params: dict) -> ActionResult:
        market = self.plugins.get("market")
        if not market:
            return ActionResult(False, error="Market plugin not configured")
        yields = await market.get_best_yields()
        self.memory.remember("yield_checks", yields)
        return ActionResult(True, data=yields)

    async def _analyze_market(self, params: dict) -> ActionResult:
        market = self.plugins.get("market")
        if not market:
            return ActionResult(False, error="Market plugin not configured")
        analysis = await market.get_summary()
        self.memory.remember("market_analysis", analysis)
        return ActionResult(True, data=analysis)

    async def _send_alert(self, params: dict) -> ActionResult:
        alerts = self.plugins.get("alerts")
        if not alerts:
            return ActionResult(False, error="Alerts plugin not configured")
        message = params.get("message", "")
        level = params.get("level", "info")
        success = await alerts.send(message, level)
        return ActionResult(success=success)

    async def _update_goals(self, params: dict) -> ActionResult:
        """审视并更新目标"""
        goals = params.get("goals", [])
        if goals:
            for g in goals:
                self.memory.remember("goals", g)
        return ActionResult(True, data={"updated_goals": len(goals)})

    async def _deposit(self, params: dict) -> ActionResult:
        wallet = self.plugins.get("wallet")
        if not wallet:
            return ActionResult(False, error="Wallet plugin not configured")
        result = await wallet.deposit(params)
        return ActionResult(
            success=result.get("success", False),
            data=result,
        )

    async def _withdraw(self, params: dict) -> ActionResult:
        wallet = self.plugins.get("wallet")
        if not wallet:
            return ActionResult(False, error="Wallet plugin not configured")
        result = await wallet.withdraw(params)
        return ActionResult(
            success=result.get("success", False),
            data=result,
        )

    async def _generate_report(self, params: dict) -> ActionResult:
        """生成运营报告"""
        stats = self.memory.get_stats()
        portfolio = self.memory.get_portfolio()
        recent_actions = self.memory.recall("actions", 20, since_hours=24)

        action_summary = {}
        for a in recent_actions:
            atype = a.get("action", "unknown")
            action_summary[atype] = action_summary.get(atype, 0) + 1

        report = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "memory_stats": stats,
            "portfolio": portfolio,
            "actions_today": action_summary,
            "total_memories": sum(stats.values()),
        }

        # 发送到 Telegram
        alerts = self.plugins.get("alerts")
        if alerts:
            report_text = self._format_report(report)
            await alerts.send(report_text, "info")

        return ActionResult(True, data=report)

    async def _do_nothing(self, params: dict) -> ActionResult:
        """有意识地选择不做任何事情"""
        return ActionResult(
            True,
            data={"note": "Consciously chose to wait"},
        )

    def _format_report(self, report: dict) -> str:
        lines = [
            f"📊 每日报告 ({report['date']})",
            f"",
            f"📝 总记忆数: {report['total_memories']}",
        ]
        if report["actions_today"]:
            lines.append("📋 今日行动:")
            for action, count in report["actions_today"].items():
                lines.append(f"  • {action}: {count} 次")
        if report["portfolio"]:
            lines.append(f"💼 资产: {report['portfolio']}")
        return "\n".join(lines)
