#!/usr/bin/env python3
"""
main.py — Agent 生命的起点

运行方式:
    python main.py

它会永远运行，直到你按 Ctrl+C 或杀死进程。
即使崩溃，supervisor.sh 会自动重启它。
"""

import asyncio
import signal
import sys
import os

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.agent import AutonomousAgent


def main():
    agent = AutonomousAgent()

    # 优雅关闭：捕获 Ctrl+C
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _shutdown(sig, frame):
        print("\n\n🛑 收到停止信号，正在优雅关闭...")
        agent._is_alive = False
        # 给 Agent 3 秒钟做清理
        loop.call_later(3, loop.stop)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        loop.run_until_complete(agent.live())
    except (KeyboardInterrupt, RuntimeError):
        print("\n🛑 Agent 已停止")
    except Exception as e:
        print(f"\n🚨 致命错误: {e}")
        sys.exit(1)
    finally:
        loop.close()


if __name__ == "__main__":
    main()
