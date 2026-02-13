"""
wallet.py — 钱包能力插件（AgentKit 集成点）

当前实现：模拟模式。
真实集成：通过 HTTP 调用 ElizaOS 的 AgentKit Plugin，
或直接使用 Coinbase AgentKit Python SDK。
"""

from config import settings


class WalletPlugin:
    def __init__(self):
        self.network = settings.CDP_NETWORK_ID
        self.enabled = bool(settings.CDP_API_KEY_NAME)
        self.simulated = not self.enabled

    async def get_balance(self) -> dict:
        if self.simulated:
            return {"ETH": 0.5, "USDC": 100.0, "network": self.network, "simulated": True}

        # 真实实现：
        # from coinbase_agentkit import AgentKit, CdpWalletProvider, CdpWalletProviderConfig
        # wallet_provider = CdpWalletProvider(CdpWalletProviderConfig(...))
        # agent_kit = AgentKit(AgentKitConfig(wallet_provider=wallet_provider))
        # ... 查询余额
        return {}

    async def deposit(self, params: dict) -> dict:
        protocol = params.get("protocol", "aave")
        amount = params.get("amount", 0)
        token = params.get("token", "USDC")

        if self.simulated:
            print(f"💰 [SIMULATED DEPOSIT] {amount} {token} → {protocol}")
            return {"success": True, "simulated": True, "tx_hash": "sim_0x123"}

        # 真实实现：通过 AgentKit 执行链上 deposit
        return {"success": False, "error": "Wallet not configured"}

    async def withdraw(self, params: dict) -> dict:
        protocol = params.get("protocol", "aave")
        amount = params.get("amount", 0)
        token = params.get("token", "USDC")

        if self.simulated:
            print(f"💰 [SIMULATED WITHDRAW] {amount} {token} ← {protocol}")
            return {"success": True, "simulated": True, "tx_hash": "sim_0x456"}

        return {"success": False, "error": "Wallet not configured"}
