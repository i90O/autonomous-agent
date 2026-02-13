"""
memory.py — Agent 的持久化记忆系统

使用 SQLite 存储。即使进程崩溃重启，Agent 也不会失忆。
记忆分类存储：事件、行动、目标、世界状态、经验教训等。
"""

import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from config import settings


class Memory:
    """
    Agent 的大脑存储。

    设计原则：
    - 所有写操作立即持久化（不丢数据）
    - 读操作支持按类别、时间范围检索
    - 自动清理过期记忆（防止数据库无限增长）
    """

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or settings.DB_PATH
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS memories (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                category    TEXT    NOT NULL,
                content     TEXT    NOT NULL,
                timestamp   REAL    NOT NULL,
                expires_at  REAL    DEFAULT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_mem_cat
                ON memories(category, timestamp DESC);

            CREATE TABLE IF NOT EXISTS kv (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
        """)
        self.conn.commit()

    # ── 核心读写 ──────────────────────────────────────

    def remember(self, category: str, content: Any, ttl_hours: float | None = None):
        """
        记住一件事。

        category: 分类标签，如 "actions", "events", "goals", "errors"
        content:  任意可 JSON 序列化的内容
        ttl_hours: 多少小时后自动过期（None = 永不过期）
        """
        expires = time.time() + ttl_hours * 3600 if ttl_hours else None
        self.conn.execute(
            "INSERT INTO memories (category, content, timestamp, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (category, json.dumps(content, ensure_ascii=False, default=str),
             time.time(), expires),
        )
        self.conn.commit()

    def recall(self, category: str, limit: int = 10,
               since_hours: float | None = None) -> list[dict]:
        """
        回忆某类事情（最新的排在前面）。

        since_hours: 只检索最近 N 小时内的记忆
        """
        query = (
            "SELECT content, timestamp FROM memories "
            "WHERE category = ? "
            "AND (expires_at IS NULL OR expires_at > ?) "
        )
        params: list[Any] = [category, time.time()]

        if since_hours:
            query += "AND timestamp > ? "
            params.append(time.time() - since_hours * 3600)

        query += "ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        rows = self.conn.execute(query, params).fetchall()
        results = []
        for r in rows:
            try:
                results.append(json.loads(r["content"]))
            except json.JSONDecodeError:
                results.append({"raw": r["content"]})
        return results

    def count(self, category: str, since_hours: float | None = None) -> int:
        """某类记忆的数量"""
        query = "SELECT COUNT(*) FROM memories WHERE category = ?"
        params: list[Any] = [category]
        if since_hours:
            query += " AND timestamp > ?"
            params.append(time.time() - since_hours * 3600)
        return self.conn.execute(query, params).fetchone()[0]

    # ── 键值存储（用于状态变量） ─────────────────────

    def set_state(self, key: str, value: Any):
        """设置一个状态变量（覆盖式写入）"""
        self.conn.execute(
            "INSERT OR REPLACE INTO kv (key, value, updated_at) VALUES (?, ?, ?)",
            (key, json.dumps(value, ensure_ascii=False, default=str), time.time()),
        )
        self.conn.commit()

    def get_state(self, key: str, default: Any = None) -> Any:
        """读取一个状态变量"""
        row = self.conn.execute(
            "SELECT value FROM kv WHERE key = ?", (key,)
        ).fetchone()
        if row:
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return row["value"]
        return default

    # ── 便捷方法 ──────────────────────────────────────

    def get_last_action(self) -> dict | None:
        results = self.recall("actions", 1)
        return results[0] if results else None

    def get_current_goals(self) -> list[dict]:
        return self.recall("goals", 20)

    def get_recent_errors(self, hours: float = 1) -> list[dict]:
        return self.recall("errors", 20, since_hours=hours)

    def get_portfolio(self) -> dict:
        return self.get_state("portfolio") or {}

    def is_action_blocked(self, action_type: str) -> tuple[bool, str]:
        """检查某类行动是否被暂时封锁"""
        blocked = self.recall("blocked_action_types", 50)
        for b in blocked:
            if b.get("action") == action_type:
                if b.get("until", 0) > time.time():
                    return True, b.get("reason", "unknown")
        return False, ""

    # ── 维护 ──────────────────────────────────────────

    def cleanup(self, max_age_days: int = 30):
        """清理过期和过老的记忆"""
        now = time.time()
        # 删除已过期的
        self.conn.execute(
            "DELETE FROM memories WHERE expires_at IS NOT NULL AND expires_at < ?",
            (now,),
        )
        # 删除超过 max_age_days 的非关键记忆
        cutoff = now - max_age_days * 86400
        keep_categories = ("goals", "lessons", "system_state")
        placeholders = ",".join("?" for _ in keep_categories)
        self.conn.execute(
            f"DELETE FROM memories WHERE timestamp < ? "
            f"AND category NOT IN ({placeholders})",
            (cutoff, *keep_categories),
        )
        self.conn.commit()

    def get_stats(self) -> dict:
        """记忆系统统计"""
        rows = self.conn.execute(
            "SELECT category, COUNT(*) as cnt FROM memories GROUP BY category"
        ).fetchall()
        return {r["category"]: r["cnt"] for r in rows}

    def close(self):
        self.conn.close()
