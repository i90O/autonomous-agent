"""
twitter.py — Twitter 能力插件

当前实现：模拟模式（打印推文但不实际发送）。
集成方式（二选一）：
  1. 直接对接 Twitter API（需要 API Key）
  2. 通过 HTTP 调用 ElizaOS 的 Twitter Plugin

切换到真实模式只需修改 post_tweet / reply 方法的实现。
"""

import time
from datetime import datetime

from config import settings


class TwitterPlugin:
    def __init__(self):
        self.username = settings.TWITTER_USERNAME
        self.enabled = bool(self.username)
        self.simulated = not self.enabled  # 没有凭证时进入模拟模式
        self._tweet_count = 0

    async def post_tweet(self, content: str) -> dict:
        """
        发布推文。

        返回: {"success": bool, "tweet_id": str}
        """
        if len(content) > 280:
            content = content[:277] + "..."

        if self.simulated:
            # 模拟模式：打印但不发送
            self._tweet_count += 1
            print(f"\n{'='*50}")
            print(f"🐦 [SIMULATED TWEET #{self._tweet_count}]")
            print(f"   {content}")
            print(f"   📅 {datetime.now():%Y-%m-%d %H:%M}")
            print(f"{'='*50}\n")
            return {
                "success": True,
                "tweet_id": f"sim_{self._tweet_count}_{int(time.time())}",
                "simulated": True,
            }

        # ── 真实发送 ──
        # 方式 1: 直接用 Twitter API
        # 需要 pip install tweepy
        # import tweepy
        # client = tweepy.Client(
        #     consumer_key=..., consumer_secret=...,
        #     access_token=..., access_token_secret=...
        # )
        # resp = client.create_tweet(text=content)
        # return {"success": True, "tweet_id": resp.data["id"]}

        # 方式 2: 通过 ElizaOS REST API
        # import aiohttp
        # async with aiohttp.ClientSession() as session:
        #     async with session.post(
        #         "http://localhost:3000/api/tweet",
        #         json={"content": content}
        #     ) as resp:
        #         data = await resp.json()
        #         return {"success": resp.status == 200, **data}

        return {"success": False, "error": "No Twitter credentials configured"}

    async def reply(self, tweet_id: str, content: str) -> dict:
        """回复一条推文"""
        if self.simulated:
            print(f"🐦 [SIMULATED REPLY to {tweet_id}]: {content[:100]}")
            return {"success": True, "simulated": True}
        return {"success": False, "error": "Not implemented"}

    async def get_mentions(self) -> list[dict]:
        """获取最近的 @ 提及"""
        if self.simulated:
            return []
        # 真实实现：调用 Twitter API 的 mentions_timeline
        return []
