"""
market_data.py — 市场数据插件

整合 CoinGecko + DeFiLlama 数据，
并通过 LLM 生成分析和推文内容。
"""

import aiohttp
from datetime import datetime


class MarketDataPlugin:
    """市场数据能力"""

    async def get_prices(self) -> dict:
        """获取主要加密货币价格"""
        try:
            async with aiohttp.ClientSession() as session:
                url = "https://api.coingecko.com/api/v3/simple/price"
                params = {
                    "ids": "bitcoin,ethereum,solana",
                    "vs_currencies": "usd",
                    "include_24hr_change": "true",
                    "include_market_cap": "true",
                }
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        return await resp.json()
        except Exception as e:
            return {"error": str(e)}
        return {}

    async def get_best_yields(self) -> dict:
        """获取最优稳定币收益"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://yields.llama.fi/pools",
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        pools = data.get("data", [])
                        good = [
                            p for p in pools
                            if p.get("stablecoin")
                            and p.get("tvlUsd", 0) > 1_000_000
                            and p.get("apy", 0) > 2
                            and p.get("chain") in ("Ethereum", "Base", "Arbitrum")
                        ]
                        good.sort(key=lambda x: x.get("apy", 0), reverse=True)
                        return {
                            "top_yields": [
                                {
                                    "protocol": p["project"],
                                    "chain": p["chain"],
                                    "pool": p["symbol"],
                                    "apy": round(p["apy"], 2),
                                    "tvl": round(p["tvlUsd"]),
                                }
                                for p in good[:5]
                            ]
                        }
        except Exception as e:
            return {"error": str(e)}
        return {}

    async def get_defi_tvl(self) -> dict:
        """获取 DeFi TVL 概览"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://api.llama.fi/v2/chains",
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as resp:
                    if resp.status == 200:
                        chains = await resp.json()
                        total = sum(c.get("tvl", 0) for c in chains)
                        top5 = sorted(
                            chains, key=lambda x: x.get("tvl", 0), reverse=True
                        )[:5]
                        return {
                            "total_tvl_billions": round(total / 1e9, 1),
                            "top_chains": [
                                {"name": c["name"], "tvl_b": round(c["tvl"] / 1e9, 1)}
                                for c in top5
                            ],
                        }
        except Exception as e:
            return {"error": str(e)}
        return {}

    async def get_summary(self) -> dict:
        """综合市场摘要（用于生成推文和分析）"""
        prices = await self.get_prices()
        tvl = await self.get_defi_tvl()

        # 构建简洁的推文文本
        lines = []
        now = datetime.now().strftime("%H:%M")

        if "bitcoin" in prices:
            btc = prices["bitcoin"]
            change = btc.get("usd_24h_change", 0)
            arrow = "📈" if change >= 0 else "📉"
            lines.append(f"{arrow} BTC ${btc['usd']:,.0f} ({change:+.1f}%)")

        if "ethereum" in prices:
            eth = prices["ethereum"]
            change = eth.get("usd_24h_change", 0)
            arrow = "📈" if change >= 0 else "📉"
            lines.append(f"{arrow} ETH ${eth['usd']:,.0f} ({change:+.1f}%)")

        if tvl.get("total_tvl_billions"):
            lines.append(f"🏦 DeFi TVL: ${tvl['total_tvl_billions']}B")

        tweet_text = f"[{now}] 市场速报\n" + "\n".join(lines)

        return {
            "prices": prices,
            "tvl": tvl,
            "tweet_text": tweet_text,
            "timestamp": datetime.now().isoformat(),
        }

    async def research(self, topic: str) -> dict:
        """
        研究某个话题。
        当前用 API 数据替代浏览器。
        后续可以集成 Browser Use 做更深度的研究。
        """
        prices = await self.get_prices()
        yields = await self.get_best_yields()
        return {
            "topic": topic,
            "prices": prices,
            "yields": yields,
            "note": "基于 API 数据的快速研究",
        }
