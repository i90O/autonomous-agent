"""
agent.py — Agent 主体

这是一个永远活着的实体。
它感知世界、自主思考、执行行动、反思结果、持续循环。
"""

import asyncio
import time
import traceback
from datetime import datetime

from config import settings
from core.memory import Memory
from core.perception import PerceptionSystem, Event, EventType
from core.thinking import ThinkingEngine
from core.action import ActionExecutor, ActionResult
from core.risk import RiskController

from plugins.alerts import AlertsPlugin
from plugins.twitter import TwitterPlugin
from plugins.market_data import MarketDataPlugin
from plugins.wallet import WalletPlugin


class AutonomousAgent:
    """
    自主 AI Agent。

    调用 agent.live() 后它会永远运行，
    直到被显式停止或进程被杀死。
    即使崩溃重启，它也能从记忆中恢复状态。
    """

    def __init__(self):
        # 核心系统
        self.memory = Memory()
        self.risk = RiskController()
        self.perception = PerceptionSystem()
        self.thinking = ThinkingEngine(self.memory, self.risk)

        # 插件
        self.plugins = {
            "alerts": AlertsPlugin(),
            "twitter": TwitterPlugin(),
            "market": MarketDataPlugin(),
            "wallet": WalletPlugin(),
        }
        self.executor = ActionExecutor(self.memory, self.plugins)

        # 状态
        self._start_time = time.time()
        self._is_alive = True
        self._think_count = 0
        self._action_count = 0

    # ── 生命循环 ──────────────────────────────────────

    async def live(self):
        """
        Agent 的生命。调用后永远不会返回。

        三个并发协程：
        1. 感知系统：持续监听外部事件
        2. 决策循环：感知 → 思考 → 行动 → 反思
        3. 心跳：记录存活状态
        """
        await self._boot()

        try:
            await asyncio.gather(
                self.perception.start(),
                self._decision_loop(),
                self._heartbeat(),
                self._maintenance(),
            )
        except asyncio.CancelledError:
            await self._shutdown()
        except Exception as e:
            await self._handle_fatal_error(e)

    async def _boot(self):
        """启动或从崩溃中恢复"""
        alerts: AlertsPlugin = self.plugins["alerts"]

        # 检查是否从崩溃中恢复
        last_state = self.memory.get_state("system_status")
        if last_state and last_state.get("status") == "RUNNING":
            last_time = last_state.get("timestamp", "unknown")
            msg = (
                f"🔄 Agent 重启恢复\n"
                f"上次活跃: {last_time}\n"
                f"正在恢复状态..."
            )
            await alerts.send(msg, "startup")

            # 检查未完成的任务
            pending = self.memory.recall("pending_tasks", 10)
            if pending:
                await alerts.send(
                    f"发现 {len(pending)} 个未完成任务", "info"
                )
        else:
            # 全新启动
            await alerts.send("🚀 Agent 首次启动", "startup")

            # 设定初始目标
            self.memory.remember("goals", {
                "type": "twitter_growth",
                "description": "在 Twitter 上建立影响力",
                "target": "1000 粉丝",
                "status": "active",
            })
            self.memory.remember("goals", {
                "type": "yield_farming",
                "description": "通过稳定币收益获得被动收入",
                "target": "年化 > 5%",
                "status": "active",
            })
            self.memory.remember("goals", {
                "type": "daily_content",
                "description": "每天发布 3-5 条高质量推文",
                "target": "3 条/天",
                "status": "active",
            })

        # 更新系统状态
        self.memory.set_state("system_status", {
            "status": "RUNNING",
            "timestamp": datetime.now().isoformat(),
            "boot_type": "recovery" if last_state else "fresh",
        })

        # 显示启动信息
        self._print_banner()

    async def _shutdown(self):
        """优雅关闭"""
        self._is_alive = False
        self.memory.set_state("system_status", {
            "status": "STOPPED",
            "timestamp": datetime.now().isoformat(),
        })
        alerts: AlertsPlugin = self.plugins["alerts"]
        await alerts.send("⏹️ Agent 正在关闭", "warning")
        self.perception.stop()
        self.memory.close()

    # ── 核心决策循环 ──────────────────────────────────

    async def _decision_loop(self):
        """
        永不停止的决策循环。

        这不是 cron。Agent 自己决定做什么、什么时候做。
        """
        # 等待感知系统初始化
        await asyncio.sleep(3)

        while self._is_alive:
            try:
                # 1. 收集待处理事件
                events = await self.perception.collect_events()

                # 2. 判断是否需要思考
                should_think = self._should_think(events)

                if should_think:
                    # 3. 思考：我该做什么？
                    self._think_count += 1
                    self._log(
                        f"🧠 开始第 {self._think_count} 次思考 "
                        f"(触发事件: {len(events)} 个)"
                    )

                    decisions = self.thinking.think(events)

                    if not decisions:
                        self._log("💤 决定: 当前无需行动")
                    else:
                        for d in decisions:
                            if d.get("action") == "DO_NOTHING":
                                self._log(
                                    f"💤 决定: 不做任何事 "
                                    f"({d.get('reason', '')})"
                                )
                                continue

                            self._action_count += 1
                            self._log(
                                f"⚡ 执行 #{self._action_count}: "
                                f"{d['action']} — {d.get('reason', '')}"
                            )

                            # 4. 执行
                            result = await self.executor.execute(d)

                            # 5. 反思
                            await self._reflect(d, result)

                    self.memory.set_state("last_think_time", time.time())

                # 短暂等待，避免 CPU 空转
                await asyncio.sleep(1)

            except Exception as e:
                self._log(f"❌ 决策循环错误: {e}", level="error")
                self.memory.remember("errors", {
                    "source": "decision_loop",
                    "error": str(e),
                    "traceback": traceback.format_exc(),
                }, ttl_hours=72)
                # 出错后多等一会
                await asyncio.sleep(15)

    def _should_think(self, events: list[Event]) -> bool:
        """
        判断是否需要启动一轮思考。

        不是每秒都思考——那太浪费 API 调用费了。
        思考的触发条件：
        1. 有高优先级事件（priority <= 3）
        2. 有事件且距离上次思考超过 1 分钟
        3. 没有事件但距离上次思考超过 THINK_INTERVAL
        """
        last_think = self.memory.get_state("last_think_time") or 0
        elapsed = time.time() - last_think

        # 高优先级事件立即触发思考
        high_priority = any(e.priority <= 3 for e in events)
        if high_priority:
            return True

        # 有事件 + 冷却期已过
        if events and elapsed > 60:
            return True

        # 无事件但周期性自省时间到了
        if elapsed > settings.THINK_INTERVAL:
            return True

        return False

    async def _reflect(self, decision: dict, result: ActionResult):
        """
        反思一次行动的结果。
        成功 → 记录经验。
        失败 → 分析原因，必要时封锁该类行动。
        """
        action = decision.get("action", "")

        if result.success:
            self.memory.remember("successes", {
                "action": action,
                "reason": decision.get("reason", ""),
                "data": result.data,
            }, ttl_hours=168)  # 保留 1 周
        else:
            self._log(
                f"⚠️ {action} 失败: {result.error}", level="warning"
            )
            self.memory.remember("failures", {
                "action": action,
                "error": result.error,
            }, ttl_hours=168)

            # 检查是否需要封锁该类行动
            recent_failures = self.memory.recall("failures", 10, since_hours=2)
            same_type = [f for f in recent_failures if f.get("action") == action]

            if len(same_type) >= 3:
                self._log(
                    f"🚫 {action} 连续失败 {len(same_type)} 次，暂停 1 小时",
                    level="warning"
                )
                self.memory.remember("blocked_action_types", {
                    "action": action,
                    "reason": f"连续失败 {len(same_type)} 次",
                    "until": time.time() + 3600,
                })
                alerts: AlertsPlugin = self.plugins["alerts"]
                await alerts.send(
                    f"⚠️ {action} 已暂停 1 小时 (连续失败 {len(same_type)} 次)",
                    "warning"
                )

    # ── 心跳 ──────────────────────────────────────────

    async def _heartbeat(self):
        """每 60 秒记录一次 Agent 存活状态"""
        while self._is_alive:
            uptime_hours = (time.time() - self._start_time) / 3600
            self.memory.set_state("heartbeat", {
                "alive": True,
                "uptime_hours": round(uptime_hours, 2),
                "thinks": self._think_count,
                "actions": self._action_count,
                "timestamp": datetime.now().isoformat(),
            })
            await asyncio.sleep(60)

    # ── 维护 ──────────────────────────────────────────

    async def _maintenance(self):
        """定期维护任务"""
        while self._is_alive:
            # 每 6 小时清理过期记忆
            self.memory.cleanup(max_age_days=30)
            await asyncio.sleep(21600)

    # ── 错误处理 ──────────────────────────────────────

    async def _handle_fatal_error(self, error: Exception):
        """处理致命错误"""
        self.memory.set_state("system_status", {
            "status": "CRASHED",
            "error": str(error),
            "timestamp": datetime.now().isoformat(),
        })
        self.memory.remember("errors", {
            "source": "fatal",
            "error": str(error),
            "traceback": traceback.format_exc(),
        })
        alerts: AlertsPlugin = self.plugins["alerts"]
        await alerts.send(
            f"🚨 Agent 致命错误!\n{error}\n进程即将退出",
            "error"
        )
        self.memory.close()
        raise error

    # ── 工具方法 ──────────────────────────────────────

    def _log(self, message: str, level: str = "info"):
        ts = datetime.now().strftime("%H:%M:%S")
        prefix = {"info": "   ", "warning": "⚠️", "error": "❌"}.get(level, "   ")
        print(f"[{ts}] {prefix} {message}")

    def _print_banner(self):
        print(r"""
    ╔══════════════════════════════════════════╗
    ║   🤖 Autonomous AI Agent v1.0           ║
    ║                                          ║
    ║   永远活着。自主感知。自主决策。         ║
    ║                                          ║
    ║   Ctrl+C 停止                            ║
    ╚══════════════════════════════════════════╝
        """)
        status = []
        for name, p in self.plugins.items():
            enabled = getattr(p, "enabled", True)
            sim = getattr(p, "simulated", False)
            if sim:
                status.append(f"  {name}: 🟡 模拟模式")
            elif enabled:
                status.append(f"  {name}: 🟢 已启用")
            else:
                status.append(f"  {name}: ⚪ 未配置")

        print("插件状态:")
        for s in status:
            print(s)
        print(f"\n思考间隔: {settings.THINK_INTERVAL}s")
        print(f"LLM: {settings.LLM_PROVIDER} / {settings.LLM_MODEL}")
        print(f"风控: 单笔≤${settings.RISK_MAX_SINGLE_TRADE_USD} | "
              f"日限≤${settings.RISK_MAX_DAILY_SPEND_USD}")
        print()
