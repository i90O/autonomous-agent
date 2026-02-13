#!/bin/bash
# ============================================================
# supervisor.sh — 进程守护脚本
#
# 即使 Agent 进程崩溃（内存溢出、未捕获异常等），
# 这个脚本会在 10 秒后自动重启它。
#
# 使用方式:
#   chmod +x scripts/supervisor.sh
#   ./scripts/supervisor.sh
#
# 后台运行:
#   nohup ./scripts/supervisor.sh > logs/supervisor.log 2>&1 &
#
# 停止:
#   kill $(cat agent.pid)     # 停止 Agent
#   kill $(cat supervisor.pid) # 停止守护进程
# ============================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# 创建日志目录
mkdir -p logs

# 记录守护进程自己的 PID
echo $$ > supervisor.pid

# 配置
MAX_RESTARTS=100        # 最大重启次数（防止无限循环）
RESTART_DELAY=10        # 重启间隔（秒）
CRASH_WINDOW=300        # 如果在这个时间窗口内连续崩溃 5 次，停止重启
MAX_CRASHES_IN_WINDOW=5

restart_count=0
crash_times=()

echo "=========================================="
echo " 🛡️  Agent 守护进程已启动"
echo " PID: $$"
echo " 项目: $PROJECT_DIR"
echo " 最大重启: $MAX_RESTARTS"
echo "=========================================="

cleanup() {
    echo ""
    echo "🛑 守护进程收到停止信号"
    if [ -f agent.pid ]; then
        AGENT_PID=$(cat agent.pid)
        if kill -0 "$AGENT_PID" 2>/dev/null; then
            echo "正在停止 Agent (PID: $AGENT_PID)..."
            kill "$AGENT_PID"
            wait "$AGENT_PID" 2>/dev/null
        fi
        rm -f agent.pid
    fi
    rm -f supervisor.pid
    echo "✅ 所有进程已停止"
    exit 0
}

trap cleanup SIGINT SIGTERM

while [ $restart_count -lt $MAX_RESTARTS ]; do
    echo ""
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 🚀 启动 Agent (第 $((restart_count + 1)) 次)"

    # 启动 Agent
    python3 main.py >> logs/agent.log 2>&1 &
    AGENT_PID=$!
    echo $AGENT_PID > agent.pid
    echo "Agent PID: $AGENT_PID"

    # 等待 Agent 进程结束
    wait $AGENT_PID
    EXIT_CODE=$?

    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Agent 退出，退出码: $EXIT_CODE"

    # 记录崩溃时间
    NOW=$(date +%s)
    crash_times+=("$NOW")

    # 检查是否在短时间内频繁崩溃
    # 只保留时间窗口内的崩溃记录
    recent_crashes=0
    new_crash_times=()
    for ct in "${crash_times[@]}"; do
        if [ $((NOW - ct)) -lt $CRASH_WINDOW ]; then
            recent_crashes=$((recent_crashes + 1))
            new_crash_times+=("$ct")
        fi
    done
    crash_times=("${new_crash_times[@]}")

    if [ $recent_crashes -ge $MAX_CRASHES_IN_WINDOW ]; then
        echo ""
        echo "🚨 在 ${CRASH_WINDOW}秒 内崩溃 ${recent_crashes} 次，停止重启！"
        echo "请检查日志: logs/agent.log"
        echo "手动修复后重新运行: ./scripts/supervisor.sh"
        rm -f agent.pid supervisor.pid
        exit 1
    fi

    # 如果是正常退出（exit code 0），不重启
    if [ $EXIT_CODE -eq 0 ]; then
        echo "✅ Agent 正常退出，不重启"
        rm -f agent.pid supervisor.pid
        exit 0
    fi

    restart_count=$((restart_count + 1))
    echo "⏳ ${RESTART_DELAY}秒 后重启..."
    sleep $RESTART_DELAY
done

echo ""
echo "🚨 已达到最大重启次数 ($MAX_RESTARTS)，停止守护"
rm -f agent.pid supervisor.pid
exit 1
