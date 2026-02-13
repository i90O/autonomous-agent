#!/usr/bin/env python3
"""
demo.py — 零配置演示模式

不需要任何 API Key。Agent 使用模拟 LLM 运行，
让你亲眼看到整个 感知→思考→决策→行动→反思 循环的完整运作。

运行:
    python demo.py

观察 Agent 如何自主判断"现在该做什么"——
它会根据收到的市场数据事件自主生成推文、检查收益率、发送报告，
或者决定什么都不做。
"""

import asyncio
import json
import os
import signal
import sys
import time
import random
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ── 在导入之前设置环境，让 settings 满意 ──────────
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("LLM_MODEL", "mock")
os.environ.setdefault("THINK_INTERVAL_SECONDS", "30")  # 演示模式加快节奏

from core.memory import Memory
from core.perception import PerceptionSystem, Event, EventType
from core.thinking import ThinkingEngine, LLM, AVAILABLE_ACTIONS
from core.action import ActionExecutor, ActionResult
from core.risk import RiskController
from plugins.alerts import AlertsPlugin
from plugins.twitter import TwitterPlugin
from plugins.market_data import MarketDataPlugin
from plugins.wallet import WalletPlugin


# ── 模拟 LLM ─────────────────────────────────────────

class MockLLM:
    """
    模拟 LLM：不调用任何 API，基于简单规则产出决策。
    用于演示 Agent 的自主运行逻辑。
    """

    def invoke(self, system_prompt: str, user_prompt: str) -> str:
        # 解析上下文
        try:
            # 从 user_prompt 中提取 JSON 上下文
            ctx_start = user_prompt.find("{")
            ctx_end = user_prompt.find("\n\n你可以执行的行动类型")
            if ctx_start >= 0 and ctx_end > ctx_start:
                ctx_str = user_prompt[ctx_start:ctx_end]
                context = json.loads(ctx_str)
            else:
                context = {}
        except (json.JSONDecodeError, ValueError):
            context = {}

        decisions = []

        # 提取上下文信息
        events = context.get("events", [])
        hours_since_tweet = context.get("hours_since_last_tweet")
        tweets_today = context.get("tweets_today", 0)
        risk_status = context.get("risk_status", {})

        # ── 规则引擎（模拟 LLM 推理） ──

        # 1. 如果有价格变动事件 → 分析市场
        price_events = [e for e in events if e.get("type") == "price_change"]
        if price_events:
            big_move = any(
                abs(e.get("data", {}).get("change_24h", 0)) > 3
                for e in price_events
            )
            if big_move:
                decisions.append({
                    "action": "ANALYZE_MARKET",
                    "priority": "HIGH",
                    "reason": "检测到显著价格波动，生成市场分析",
                    "params": {}
                })

        # 2. 如果该发推文了
        should_tweet = (
            (hours_since_tweet is None or hours_since_tweet > 3)
            and tweets_today < 5
        )
        if should_tweet:
            tweet_types = [
                "市场速报 + 关键数据",
                "DeFi 收益率洞察",
                "链上数据分析观察",
                "引发讨论的开放问题",
            ]
            decisions.append({
                "action": "POST_TWEET",
                "priority": "MEDIUM",
                "reason": f"距离上次发推已过 {hours_since_tweet or '未知'} 小时",
                "params": {"content_type": random.choice(tweet_types)}
            })

        # 3. 如果有收益率更新
        yield_events = [e for e in events if e.get("type") == "yield_update"]
        if yield_events:
            decisions.append({
                "action": "CHECK_YIELDS",
                "priority": "MEDIUM",
                "reason": "收到收益率数据更新，检查是否有更优机会",
                "params": {}
            })

        # 4. 如果是每日重置
        daily_events = [e for e in events if e.get("type") == "daily_reset"]
        if daily_events:
            decisions.append({
                "action": "GENERATE_REPORT",
                "priority": "HIGH",
                "reason": "新的一天开始，生成昨日运营报告",
                "params": {}
            })

        # 5. 如果是目标回顾
        goal_events = [e for e in events if e.get("type") == "goal_review"]
        if goal_events:
            decisions.append({
                "action": "SEND_ALERT",
                "priority": "LOW",
                "reason": "定期目标回顾",
                "params": {
                    "message": f"📋 目标进度报告\n"
                               f"• 今日推文: {tweets_today}/3\n"
                               f"• 思考次数: 进行中\n"
                               f"• 风控状态: {'暂停' if risk_status.get('is_paused') else '正常'}",
                    "level": "info"
                }
            })

        # 6. 如果什么都没触发 → 有意识地等待
        if not decisions:
            decisions.append({
                "action": "DO_NOTHING",
                "priority": "LOW",
                "reason": "当前环境平静，无需行动。保持观察。",
                "params": {}
            })

        return json.dumps(decisions, ensure_ascii=False)


# ── 修补 ThinkingEngine 使用 MockLLM ─────────────────

def patch_thinking_engine(engine: ThinkingEngine):
    """替换真实 LLM 为模拟 LLM"""
    engine.llm = MockLLM()


# ── 注入模拟事件（让演示更生动） ────────────────────

async def inject_demo_events(perception: PerceptionSystem):
    """
    每隔一段时间注入模拟事件，
    让 Agent 有东西可以感知和反应。
    """
    await asyncio.sleep(5)  # 等 Agent 完全启动

    scenarios = [
        # 场景 1: BTC 价格大涨
        Event(
            type=EventType.PRICE_CHANGE,
            data={"coin": "bitcoin", "price": 101234, "change_24h": 5.2, "delta_since_last": 3.1},
            priority=3,
            source="demo"
        ),
        # 场景 2: 收益率更新
        Event(
            type=EventType.YIELD_UPDATE,
            data={"top_yields": [
                {"protocol": "Aave", "chain": "Base", "pool": "USDC", "apy": 8.5, "tvl": 50000000},
                {"protocol": "Compound", "chain": "Ethereum", "pool": "USDC", "apy": 6.2, "tvl": 120000000},
            ]},
            priority=6,
            source="demo"
        ),
        # 场景 3: 自省时间
        Event(
            type=EventType.SELF_REFLECTION,
            data={"trigger": "demo"},
            priority=7,
            source="demo"
        ),
        # 场景 4: ETH 小幅波动
        Event(
            type=EventType.PRICE_CHANGE,
            data={"coin": "ethereum", "price": 3456, "change_24h": -0.3, "delta_since_last": 0.5},
            priority=6,
            source="demo"
        ),
        # 场景 5: 目标回顾
        Event(
            type=EventType.GOAL_REVIEW,
            data={},
            priority=6,
            source="demo"
        ),
        # 场景 6: 再次价格变动
        Event(
            type=EventType.PRICE_CHANGE,
            data={"coin": "solana", "price": 189, "change_24h": 8.7, "delta_since_last": 4.2},
            priority=3,
            source="demo"
        ),
    ]

    for i, event in enumerate(scenarios):
        # 每 15-25 秒注入一个事件
        delay = random.randint(15, 25)
        await asyncio.sleep(delay)
        print(f"\n{'─'*50}")
        print(f"📡 [DEMO] 注入事件: {event.type.value}")
        print(f"   数据: {json.dumps(event.data, ensure_ascii=False)}")
        print(f"{'─'*50}")
        await perception.emit(event)

    # 所有预设事件播放完后，继续注入随机事件
    while True:
        await asyncio.sleep(random.randint(30, 60))
        coin = random.choice(["bitcoin", "ethereum", "solana"])
        change = round(random.uniform(-3, 5), 1)
        price = {"bitcoin": 98000, "ethereum": 3400, "solana": 180}[coin]
        price = round(price * (1 + change / 100))

        event = Event(
            type=EventType.PRICE_CHANGE,
            data={"coin": coin, "price": price, "change_24h": change, "delta_since_last": abs(change) * 0.6},
            priority=3 if abs(change) > 3 else 6,
            source="demo"
        )
        print(f"\n📡 [DEMO] 随机事件: {coin} ${price:,} ({change:+.1f}%)")
        await perception.emit(event)


# ── 演示版 Agent ─────────────────────────────────────

class DemoAgent:
    """
    演示模式 Agent。
    
    和真实 Agent 完全相同的架构，
    只是 LLM 用模拟器替代、事件用注入器生成。
    """

    def __init__(self):
        self.memory = Memory()
        self.risk = RiskController()
        self.perception = PerceptionSystem()
        self.thinking = ThinkingEngine(self.memory, self.risk)
        patch_thinking_engine(self.thinking)

        self.plugins = {
            "alerts": AlertsPlugin(),
            "twitter": TwitterPlugin(),
            "market": MarketDataPlugin(),
            "wallet": WalletPlugin(),
        }
        self.executor = ActionExecutor(self.memory, self.plugins)

        self._start_time = time.time()
        self._is_alive = True
        self._think_count = 0
        self._action_count = 0

    async def live(self):
        self._print_banner()

        # 初始化目标
        self.memory.remember("goals", {
            "type": "twitter_growth", "status": "active",
            "description": "在 Twitter 上建立影响力",
        })
        self.memory.set_state("system_status", {
            "status": "RUNNING",
            "timestamp": datetime.now().isoformat(),
            "mode": "DEMO",
        })

        print("✅ Agent 已启动。观察它如何自主感知、思考和行动...\n")
        print("💡 提示: Agent 会根据接收到的事件自主决定做什么。")
        print("   它可能发推文、分析市场、检查收益率，或者决定什么都不做。\n")

        try:
            await asyncio.gather(
                inject_demo_events(self.perception),  # 替代真实感知源
                self._decision_loop(),
                self._heartbeat(),
            )
        except asyncio.CancelledError:
            pass

    async def _decision_loop(self):
        await asyncio.sleep(2)  # 等待初始化

        while self._is_alive:
            try:
                events = await self.perception.collect_events()
                should_think = self._should_think(events)

                if should_think:
                    self._think_count += 1
                    event_desc = ", ".join(e.type.value for e in events) if events else "自省"
                    print(f"\n🧠 ═══ 第 {self._think_count} 次思考 ═══")
                    print(f"   触发: {event_desc}")

                    decisions = self.thinking.think(events)

                    if not decisions:
                        print("   结论: 无需行动")
                    else:
                        for d in decisions:
                            action = d.get("action", "")
                            reason = d.get("reason", "")

                            if action == "DO_NOTHING":
                                print(f"   💤 {reason}")
                                continue

                            self._action_count += 1
                            print(f"   ⚡ 执行: {action}")
                            print(f"      原因: {reason}")

                            result = await self.executor.execute(d)

                            if result.success:
                                print(f"      ✅ 成功")
                            else:
                                print(f"      ❌ 失败: {result.error}")

                            # 反思
                            if not result.success:
                                failures = self.memory.recall("failures", 10, since_hours=1)
                                same = [f for f in failures if f.get("action") == action]
                                if len(same) >= 3:
                                    print(f"      🚫 {action} 连续失败，暂停 1 小时")
                                    self.memory.remember("blocked_action_types", {
                                        "action": action,
                                        "reason": f"连续失败 {len(same)} 次",
                                        "until": time.time() + 3600,
                                    })

                    self.memory.set_state("last_think_time", time.time())
                    print(f"   ───────────────────────────")

                await asyncio.sleep(1)

            except Exception as e:
                print(f"   ❌ 错误: {e}")
                self.memory.remember("errors", {"error": str(e)}, ttl_hours=24)
                await asyncio.sleep(5)

    def _should_think(self, events):
        last = self.memory.get_state("last_think_time") or 0
        elapsed = time.time() - last
        if any(e.priority <= 3 for e in events):
            return True
        if events and elapsed > 15:  # 演示模式缩短冷却
            return True
        if elapsed > 30:  # 演示模式缩短自省间隔
            return True
        return False

    async def _heartbeat(self):
        while self._is_alive:
            uptime = time.time() - self._start_time
            stats = self.memory.get_stats()
            self.memory.set_state("heartbeat", {
                "uptime_s": round(uptime),
                "thinks": self._think_count,
                "actions": self._action_count,
                "memories": sum(stats.values()),
            })
            await asyncio.sleep(30)

    def _print_banner(self):
        print(r"""
    ╔══════════════════════════════════════════╗
    ║   🤖 Autonomous AI Agent — DEMO MODE    ║
    ║                                          ║
    ║   无需 API Key。模拟 LLM 运行。         ║
    ║   观察 Agent 的自主决策循环。            ║
    ║                                          ║
    ║   Ctrl+C 停止                            ║
    ╚══════════════════════════════════════════╝
        """)


def main():
    agent = DemoAgent()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _stop(sig, frame):
        print("\n\n🛑 停止演示...")
        agent._is_alive = False
        loop.call_later(2, loop.stop)

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    try:
        loop.run_until_complete(agent.live())
    except (KeyboardInterrupt, RuntimeError):
        pass
    finally:
        # 打印运行统计
        stats = agent.memory.get_stats()
        uptime = time.time() - agent._start_time
        print(f"\n{'='*50}")
        print(f"📊 演示统计:")
        print(f"   运行时长: {uptime:.0f} 秒")
        print(f"   思考次数: {agent._think_count}")
        print(f"   行动次数: {agent._action_count}")
        print(f"   记忆总数: {sum(stats.values())}")
        print(f"   记忆分类: {json.dumps(stats, indent=6)}")
        print(f"{'='*50}")
        agent.memory.close()
        loop.close()


if __name__ == "__main__":
    main()
