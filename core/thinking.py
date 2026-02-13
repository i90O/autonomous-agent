"""
thinking.py — Agent 的思考引擎

这是 Agent "意识到要做什么" 的核心。
接收事件 + 记忆 + 目标 → LLM 推理 → 产出行动决策。
"""

import json
import time
from datetime import datetime
from typing import Any

from config import settings
from core.memory import Memory
from core.perception import Event, EventType
from core.risk import RiskController


# ── LLM 适配层 ─────────────────────────────────────

class LLM:
    """统一的 LLM 调用接口"""

    def __init__(self):
        self.provider = settings.LLM_PROVIDER
        self.model = settings.LLM_MODEL
        self._client = None

    def _get_client(self):
        if self._client:
            return self._client
        if self.provider == "openai":
            from openai import OpenAI
            self._client = OpenAI(api_key=settings.OPENAI_API_KEY)
        elif self.provider == "anthropic":
            import anthropic
            self._client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        return self._client

    def invoke(self, system_prompt: str, user_prompt: str) -> str:
        client = self._get_client()
        if self.provider == "openai":
            resp = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=2000,
            )
            return resp.choices[0].message.content
        elif self.provider == "anthropic":
            resp = client.messages.create(
                model=self.model,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                temperature=0.3,
                max_tokens=2000,
            )
            return resp.content[0].text
        raise ValueError(f"Unknown provider: {self.provider}")


# ── 行动定义 ─────────────────────────────────────────

# Agent 可以执行的所有行动类型
AVAILABLE_ACTIONS = {
    "POST_TWEET": "在 Twitter 上发布一条推文",
    "REPLY_TWEET": "回复 Twitter 上的互动",
    "RESEARCH": "用浏览器搜索和研究某个话题",
    "CHECK_YIELDS": "检查当前最优 DeFi 收益率",
    "ANALYZE_MARKET": "分析当前市场数据并生成洞察",
    "SEND_ALERT": "通过 Telegram 发送告警或报告",
    "UPDATE_GOALS": "审视并更新自己的目标",
    "DEPOSIT": "将资金存入 DeFi 协议",
    "WITHDRAW": "从 DeFi 协议中取出资金",
    "GENERATE_REPORT": "生成每日/每周运营报告",
    "DO_NOTHING": "当前不需要采取任何行动",
}


class ThinkingEngine:
    """
    Agent 的大脑。

    工作流：
    1. 接收事件列表
    2. 结合记忆和目标构建「情境」
    3. 让 LLM 推理出应该做什么
    4. 通过风控过滤
    5. 返回批准的行动列表
    """

    def __init__(self, memory: Memory, risk: RiskController):
        self.llm = LLM()
        self.memory = memory
        self.risk = risk

    def think(self, events: list[Event]) -> list[dict]:
        """
        核心方法：根据当前情境产出行动决策。
        返回值是一个行动列表，每个行动是一个 dict。
        """

        # 1. 构建情境
        context = self._build_context(events)

        # 2. 如果只有低优先级的信息性事件且最近刚思考过，跳过
        if self._should_skip(events):
            return []

        # 3. LLM 推理
        decisions = self._reason(context)

        # 4. 风控过滤
        approved = self._filter_by_risk(decisions)

        # 5. 记录思考过程
        self.memory.remember("thoughts", {
            "events_count": len(events),
            "decisions_raw": len(decisions),
            "decisions_approved": len(approved),
            "timestamp": datetime.now().isoformat(),
        }, ttl_hours=48)

        return approved

    def _build_context(self, events: list[Event]) -> dict:
        """构建 LLM 需要的完整情境"""

        # 最近的行动历史（Agent 需要知道自己最近做了什么，避免重复）
        recent_actions = self.memory.recall("actions", 10, since_hours=24)

        # 当前目标
        goals = self.memory.get_current_goals()

        # 最近的错误和失败（用于避免重蹈覆辙）
        recent_errors = self.memory.get_recent_errors(hours=6)

        # 当前被封锁的行动类型
        blocked = self.memory.recall("blocked_action_types", 10)
        active_blocks = [
            b for b in blocked
            if b.get("until", 0) > time.time()
        ]

        # 风控状态
        risk_status = self.risk.get_status()

        # 资产组合
        portfolio = self.memory.get_portfolio()

        # 上次发推文的时间
        last_tweet_time = self.memory.get_state("last_tweet_time")
        hours_since_tweet = None
        if last_tweet_time:
            hours_since_tweet = round(
                (time.time() - last_tweet_time) / 3600, 1
            )

        # 今天发了多少条推文
        tweets_today = self.memory.count("tweets_sent", since_hours=24)

        return {
            "current_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "events": [
                {
                    "type": e.type.value,
                    "data": e.data,
                    "priority": e.priority,
                    "source": e.source,
                }
                for e in events[:20]  # 最多传 20 个事件
            ],
            "recent_actions": recent_actions[:5],
            "goals": goals,
            "recent_errors": recent_errors[:3],
            "blocked_actions": active_blocks,
            "risk_status": risk_status,
            "portfolio": portfolio,
            "hours_since_last_tweet": hours_since_tweet,
            "tweets_today": tweets_today,
        }

    def _should_skip(self, events: list[Event]) -> bool:
        """判断是否可以跳过本轮思考（节省 API 调用费用）"""
        if not events:
            return False  # 没有事件但被调用了，说明是自省触发，不跳过

        # 如果所有事件都是低优先级（>=8），且最近 2 分钟内思考过，跳过
        all_low = all(e.priority >= 8 for e in events)
        recent_thoughts = self.memory.recall("thoughts", 1, since_hours=0.03)
        if all_low and recent_thoughts:
            return True

        return False

    def _reason(self, context: dict) -> list[dict]:
        """调用 LLM 进行推理"""

        system_prompt = """你是一个自主运行的 AI Agent，名叫 CryptoSage。
你永远在线运行，有自己的钱包、社交媒体账号和赚钱目标。
你的创造者不会告诉你该做什么——你自己观察世界、判断情况、决定行动。

你的行为原则：
1. 有事才做，无事不扰。不要为了"看起来忙"而生成无意义任务。
2. 发推文要有节奏感：每天 3-5 条，间隔至少 2 小时。不要刷屏。
3. 涉及资金的操作要极其谨慎，宁可错过机会也不要冒不必要的风险。
4. 遇到异常先观察再行动。价格波动不一定需要你做什么。
5. 主动学习。如果某类操作反复失败，暂停它并分析原因。
6. 定期向创造者汇报工作状态（通过 Telegram）。"""

        actions_desc = "\n".join(
            f"- {k}: {v}" for k, v in AVAILABLE_ACTIONS.items()
        )

        user_prompt = f"""当前情境：
{json.dumps(context, ensure_ascii=False, indent=2)}

你可以执行的行动类型：
{actions_desc}

请根据当前情境决定你接下来要做什么。

决策规则：
- 如果距离上次发推文超过 3 小时且今天发推数 < 5，考虑发一条
- 如果有高优先级价格变动事件，考虑生成市场分析
- 如果有收益率更新，检查是否需要调整仓位
- 如果是每日重置事件，生成日报
- 如果是目标回顾事件，审视当前目标的完成进度
- 如果某个行动类型被封锁了，不要选择它
- 如果当前不需要做任何事情，就选择 DO_NOTHING

以 JSON 数组格式回复，按优先级排列（最重要的排前面）：
[
  {{
    "action": "行动类型（从上面的列表中选）",
    "priority": "HIGH / MEDIUM / LOW",
    "reason": "为什么要做这件事（一句话）",
    "params": {{具体参数，根据行动类型不同而不同}}
  }}
]

如果选择 DO_NOTHING，返回：
[{{"action": "DO_NOTHING", "priority": "LOW", "reason": "原因", "params": {{}}}}]

只返回 JSON，不要有其他内容。"""

        try:
            raw = self.llm.invoke(system_prompt, user_prompt)

            # 清理 LLM 输出（可能有 markdown 代码块包裹）
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
            if cleaned.endswith("```"):
                cleaned = cleaned.rsplit("```", 1)[0]
            cleaned = cleaned.strip()

            decisions = json.loads(cleaned)
            if not isinstance(decisions, list):
                decisions = [decisions]
            return decisions

        except json.JSONDecodeError as e:
            self.memory.remember("errors", {
                "source": "thinking_engine",
                "error": f"LLM 返回了无法解析的 JSON: {e}",
                "raw_output": raw[:500] if raw else "empty",
            })
            return []
        except Exception as e:
            self.memory.remember("errors", {
                "source": "thinking_engine",
                "error": str(e),
            })
            return []

    def _filter_by_risk(self, decisions: list[dict]) -> list[dict]:
        """通过风控系统过滤决策"""
        approved = []
        financial_actions = {"DEPOSIT", "WITHDRAW", "SWAP", "TRADE"}

        for d in decisions:
            action = d.get("action", "")

            # 检查是否被封锁
            blocked, reason = self.memory.is_action_blocked(action)
            if blocked:
                self.memory.remember("filtered_decisions", {
                    "decision": d,
                    "reason": f"Action blocked: {reason}",
                })
                continue

            # 金融操作需要额外的风控检查
            if action in financial_actions:
                params = d.get("params", {})
                allowed, reason = self.risk.pre_trade_check({
                    "amount": params.get("amount", 0),
                    "token": params.get("token", ""),
                })
                if not allowed:
                    self.memory.remember("filtered_decisions", {
                        "decision": d,
                        "reason": f"Risk check failed: {reason}",
                    })
                    continue

            approved.append(d)

        return approved
