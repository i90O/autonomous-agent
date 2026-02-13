"""
perception.py — Agent 的感知系统

事件驱动，不是轮询。
通过 WebSocket、HTTP 回调、内部定时器收集外部事件，
所有事件统一放入 event_queue 供思考引擎消费。
"""

import asyncio
import json
import time
import traceback
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import aiohttp

from config import settings


class EventType(str, Enum):
    # 外部事件
    PRICE_CHANGE = "price_change"
    LARGE_TRANSACTION = "large_tx"
    NEW_BLOCK = "new_block"

    # 数据事件
    MARKET_DATA_READY = "market_data_ready"
    YIELD_UPDATE = "yield_update"

    # 社交事件
    TWITTER_MENTION = "twitter_mention"
    NEW_FOLLOWERS = "new_followers"

    # 内部事件
    SELF_REFLECTION = "self_reflection"
    DAILY_RESET = "daily_reset"
    HEALTH_CHECK = "health_check"
    GOAL_REVIEW = "goal_review"

    # 系统事件
    STARTUP = "startup"
    ERROR = "error"


@dataclass
class Event:
    type: EventType
    data: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    priority: int = 5  # 1=最高, 10=最低
    source: str = "internal"


class PerceptionSystem:
    """
    Agent 的感知层。

    核心职责：
    1. 同时监听多个事件源（并发运行）
    2. 将所有事件归一化后放入统一的队列
    3. 按优先级排序事件
    """

    def __init__(self):
        self.event_queue: asyncio.Queue[Event] = asyncio.Queue()
        self._running = False
        self._tasks: list[asyncio.Task] = []

    async def start(self):
        """启动所有感知源（并发）"""
        self._running = True

        # 每个感知源是一个独立的协程
        listeners = [
            self._internal_timers(),
            self._price_monitor(),
            self._market_data_scanner(),
        ]

        # 如果配置了 Alchemy，启动链上事件监听
        if settings.ALCHEMY_WS_URL:
            listeners.append(self._blockchain_listener())

        # 并发启动所有监听器
        self._tasks = [asyncio.create_task(fn) for fn in listeners]

        # 发送启动事件
        await self.emit(Event(
            type=EventType.STARTUP,
            data={"listeners": len(self._tasks)},
            priority=1
        ))

    async def stop(self):
        self._running = False
        for t in self._tasks:
            t.cancel()

    async def emit(self, event: Event):
        """发射一个事件到队列"""
        await self.event_queue.put(event)

    async def collect_events(self, max_wait: float = 0.1) -> list[Event]:
        """
        从队列中收集所有待处理事件。
        非阻塞：如果没有事件，立即返回空列表。
        """
        events = []
        try:
            while True:
                event = self.event_queue.get_nowait()
                events.append(event)
        except asyncio.QueueEmpty:
            pass

        # 按优先级排序（数字越小优先级越高）
        events.sort(key=lambda e: e.priority)
        return events

    # ── 内部定时事件 ──────────────────────────────────

    async def _internal_timers(self):
        """
        Agent 的内部时钟。
        不是驱动行动的定时器，而是触发"自省"的时钟。
        Agent 收到这些事件后自己决定要不要做什么。
        """
        last_reflection = 0
        last_daily = 0
        last_goal_review = 0

        while self._running:
            now = time.time()

            # 每 THINK_INTERVAL 秒触发一次自省
            if now - last_reflection >= settings.THINK_INTERVAL:
                await self.emit(Event(
                    type=EventType.SELF_REFLECTION,
                    data={"trigger": "periodic", "interval": settings.THINK_INTERVAL},
                    priority=7,
                    source="internal_timer"
                ))
                last_reflection = now

            # 每天触发一次日重置
            current_hour = time.localtime().tm_hour
            if current_hour == 0 and now - last_daily > 3600:
                await self.emit(Event(
                    type=EventType.DAILY_RESET,
                    priority=2,
                    source="internal_timer"
                ))
                last_daily = now

            # 每 4 小时触发一次目标回顾
            if now - last_goal_review >= 14400:
                await self.emit(Event(
                    type=EventType.GOAL_REVIEW,
                    priority=6,
                    source="internal_timer"
                ))
                last_goal_review = now

            await asyncio.sleep(10)  # 10 秒检查一次内部时钟

    # ── 价格监控 ──────────────────────────────────────

    async def _price_monitor(self):
        """
        监控关键资产价格变动。
        使用 CoinGecko 免费 API（有速率限制，所以间隔较长）。
        当价格变动超过阈值时产生事件。
        """
        last_prices: dict[str, float] = {}
        THRESHOLD_PCT = 2.0  # 价格变动超过 2% 才产生事件

        while self._running:
            try:
                async with aiohttp.ClientSession() as session:
                    url = "https://api.coingecko.com/api/v3/simple/price"
                    params = {
                        "ids": "bitcoin,ethereum,solana",
                        "vs_currencies": "usd",
                        "include_24hr_change": "true",
                    }
                    async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                        if resp.status == 200:
                            data = await resp.json()

                            for coin, info in data.items():
                                price = info.get("usd", 0)
                                change_24h = info.get("usd_24h_change", 0)
                                prev = last_prices.get(coin, price)

                                # 计算自上次检查以来的变化
                                if prev > 0:
                                    delta_pct = abs(price - prev) / prev * 100
                                else:
                                    delta_pct = 0

                                if delta_pct >= THRESHOLD_PCT or not last_prices:
                                    await self.emit(Event(
                                        type=EventType.PRICE_CHANGE,
                                        data={
                                            "coin": coin,
                                            "price": price,
                                            "change_24h": round(change_24h, 2),
                                            "delta_since_last": round(delta_pct, 2),
                                        },
                                        priority=3 if delta_pct >= 5 else 5,
                                        source="coingecko"
                                    ))

                                last_prices[coin] = price

            except Exception as e:
                await self.emit(Event(
                    type=EventType.ERROR,
                    data={"source": "price_monitor", "error": str(e)},
                    priority=8,
                    source="price_monitor"
                ))

            # CoinGecko 免费版限制：每分钟 10-30 次请求
            await asyncio.sleep(120)  # 每 2 分钟检查一次

    # ── 市场数据扫描 ─────────────────────────────────

    async def _market_data_scanner(self):
        """
        定期扫描 DeFi 收益率和 TVL 数据。
        数据变化本身是"事件"——Agent 自己判断是否值得行动。
        """
        while self._running:
            try:
                async with aiohttp.ClientSession() as session:
                    # DeFiLlama: 稳定币最优收益
                    async with session.get(
                        "https://yields.llama.fi/pools",
                        timeout=aiohttp.ClientTimeout(total=30)
                    ) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            pools = data.get("data", [])

                            # 筛选优质稳定币池
                            good_pools = [
                                p for p in pools
                                if p.get("stablecoin")
                                and p.get("tvlUsd", 0) > 1_000_000
                                and p.get("apy", 0) > 3
                                and p.get("chain") in ("Ethereum", "Base", "Arbitrum")
                            ]
                            good_pools.sort(
                                key=lambda x: x.get("apy", 0), reverse=True
                            )

                            top5 = [
                                {
                                    "protocol": p["project"],
                                    "chain": p["chain"],
                                    "pool": p["symbol"],
                                    "apy": round(p["apy"], 2),
                                    "tvl": round(p["tvlUsd"]),
                                }
                                for p in good_pools[:5]
                            ]

                            await self.emit(Event(
                                type=EventType.YIELD_UPDATE,
                                data={"top_yields": top5},
                                priority=6,
                                source="defillama"
                            ))

            except Exception as e:
                await self.emit(Event(
                    type=EventType.ERROR,
                    data={"source": "market_scanner", "error": str(e)},
                    priority=8,
                    source="market_scanner"
                ))

            await asyncio.sleep(1800)  # 每 30 分钟扫描一次

    # ── 链上事件监听（WebSocket） ────────────────────

    async def _blockchain_listener(self):
        """
        通过 WebSocket 实时接收链上事件。
        这是真正的事件驱动——不是轮询，是推送。
        """
        import websockets

        while self._running:
            try:
                async with websockets.connect(settings.ALCHEMY_WS_URL) as ws:
                    # 订阅新区块
                    await ws.send(json.dumps({
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "eth_subscribe",
                        "params": ["newHeads"]
                    }))

                    async for message in ws:
                        if not self._running:
                            break
                        data = json.loads(message)

                        if "params" in data:
                            block = data["params"].get("result", {})
                            await self.emit(Event(
                                type=EventType.NEW_BLOCK,
                                data={
                                    "number": int(block.get("number", "0x0"), 16),
                                    "timestamp": int(block.get("timestamp", "0x0"), 16),
                                },
                                priority=9,  # 低优先级（信息性事件）
                                source="blockchain_ws"
                            ))

            except Exception as e:
                await self.emit(Event(
                    type=EventType.ERROR,
                    data={"source": "blockchain_ws", "error": str(e)},
                    priority=8,
                    source="blockchain_ws"
                ))
                # 断线后等待 30 秒重连
                await asyncio.sleep(30)
