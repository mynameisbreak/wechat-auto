"""SQLite 记录层：消息、发送、回复、撤回、键值游标。

设计要点：
  * 采集去重靠 `diff_window` 的窗口比对（见 diff.py），本层只负责写入；
  * 所有时间用本地时区 ISO 字符串，便于人工核对；
  * 提供 30 天滚动清理与导出，满足"全文 + sha256 + 可导出"口径。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Iterator

from .models import Message, RecallResult, SendResult, Session

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
    chat TEXT PRIMARY KEY,
    kind TEXT,
    last_seen TEXT,
    meta TEXT
);
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT,
    raw TEXT,
    fp TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    ts TEXT NOT NULL,
    direction INTEGER
);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat, id);
CREATE TABLE IF NOT EXISTS sends(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    chat TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    sha256 TEXT,
    ts TEXT NOT NULL,
    ok INTEGER NOT NULL,
    method TEXT,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_sends_chat ON sends(chat, id);
CREATE TABLE IF NOT EXISTS replies(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat TEXT NOT NULL,
    trigger_fp TEXT,
    rule_id TEXT,
    text TEXT NOT NULL,
    ts TEXT NOT NULL,
    ok INTEGER NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS recalls(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat TEXT NOT NULL,
    target TEXT NOT NULL,
    method TEXT,
    ok INTEGER NOT NULL,
    detail TEXT,
    ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv(
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        try:
            self.conn.commit()
        finally:
            self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # --- kv ---
    def set_kv(self, key: str, value: Any) -> None:
        self.conn.execute(
            "INSERT INTO kv(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )
        self.conn.commit()

    def get_kv(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return default

    # --- sessions ---
    def save_sessions(self, sessions: Iterable[Session]) -> None:
        ts = now_iso()
        self.conn.executemany(
            "INSERT INTO sessions(chat, kind, last_seen, meta) VALUES(?,?,?,?) "
            "ON CONFLICT(chat) DO UPDATE SET kind=excluded.kind, "
            "last_seen=excluded.last_seen, meta=excluded.meta",
            [
                (
                    s.name,
                    s.kind,
                    ts,
                    json.dumps(
                        {"preview": s.preview, "pinned": s.pinned, "aid": s.aid},
                        ensure_ascii=False,
                    ),
                )
                for s in sessions
            ],
        )
        self.conn.commit()

    def known_chats(self) -> list[str]:
        rows = self.conn.execute("SELECT chat FROM sessions ORDER BY last_seen DESC").fetchall()
        return [r["chat"] for r in rows]

    # --- messages ---
    def add_messages(self, msgs: list[Message]) -> int:
        if not msgs:
            return 0
        self.conn.executemany(
            "INSERT INTO messages(chat, kind, text, raw, fp, sha256, ts, direction) "
            "VALUES(?,?,?,?,?,?,?,?)",
            [
                (
                    m.chat,
                    m.kind,
                    m.text,
                    m.raw,
                    m.fp,
                    m.meta.get("sha256", ""),
                    m.ts or now_iso(),
                    None if m.direction is None else int(m.direction),
                )
                for m in msgs
            ],
        )
        self.conn.commit()
        return len(msgs)

    def messages_tail(self, chat: str, n: int) -> list[str]:
        rows = self.conn.execute(
            "SELECT fp FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, n)
        ).fetchall()
        return [r["fp"] for r in rows][::-1]

    def recent_messages(self, chat: str, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, chat, kind, text, raw, ts, direction FROM messages "
            "WHERE chat=? ORDER BY id DESC LIMIT ?",
            (chat, limit),
        ).fetchall()
        return [dict(r) for r in rows][::-1]

    def is_recent_echo(self, chat: str, text: str, within_s: float) -> bool:
        """判断这段文本是否是我们自己最近发出的（防自激循环）。"""
        since = (datetime.now().astimezone() - timedelta(seconds=within_s)).isoformat(timespec="seconds")
        row = self.conn.execute(
            "SELECT 1 FROM sends WHERE chat=? AND payload=? AND ok=1 AND ts>=? LIMIT 1",
            (chat, text, since),
        ).fetchone()
        if row:
            return True
        row = self.conn.execute(
            "SELECT 1 FROM replies WHERE chat=? AND text=? AND ts>=? LIMIT 1",
            (chat, text, since),
        ).fetchone()
        return bool(row)

    # --- sends ---
    def add_send(self, res: SendResult) -> int:
        cur = self.conn.execute(
            "INSERT INTO sends(batch_id, chat, kind, payload, sha256, ts, ok, method, detail) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                res.batch_id,
                res.chat,
                res.kind,
                res.payload,
                res.sha256,
                now_iso(),
                int(res.ok),
                res.method,
                res.detail,
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def sends_by_batch(self, batch_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM sends WHERE batch_id=? ORDER BY id", (batch_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def last_batch(self) -> str:
        row = self.conn.execute("SELECT batch_id FROM sends ORDER BY id DESC LIMIT 1").fetchone()
        return row["batch_id"] if row else ""

    def recent_sends(self, chat: str, within_s: float) -> list[dict]:
        since = (datetime.now().astimezone() - timedelta(seconds=within_s)).isoformat(timespec="seconds")
        rows = self.conn.execute(
            "SELECT * FROM sends WHERE chat=? AND ts>=? ORDER BY id", (chat, since)
        ).fetchall()
        return [dict(r) for r in rows]

    # --- replies ---
    def add_reply(self, chat: str, trigger_fp: str, rule_id: str, text: str, ok: bool, detail: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO replies(chat, trigger_fp, rule_id, text, ts, ok, detail) "
            "VALUES(?,?,?,?,?,?,?)",
            (chat, trigger_fp, rule_id, text, now_iso(), int(ok), detail),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def replies_today(self, chat: str) -> int:
        day = datetime.now().astimezone().date().isoformat()
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM replies WHERE chat=? AND ts>=?", (chat, day)
        ).fetchone()
        return int(row["c"])

    def last_reply_ts(self, chat: str) -> str:
        row = self.conn.execute(
            "SELECT ts FROM replies WHERE chat=? ORDER BY id DESC LIMIT 1", (chat,)
        ).fetchone()
        return row["ts"] if row else ""

    # --- recalls ---
    def add_recall(self, res: RecallResult) -> int:
        cur = self.conn.execute(
            "INSERT INTO recalls(chat, target, method, ok, detail, ts) VALUES(?,?,?,?,?,?)",
            (res.chat, res.target, res.method, int(res.ok), res.detail, now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def recall_history(self, chat: str, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM recalls WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    # --- 维护 ---
    def prune(self, keep_days: int) -> int:
        cutoff = (datetime.now().astimezone() - timedelta(days=keep_days)).isoformat(timespec="seconds")
        removed = 0
        for table in ("messages", "sends", "replies", "recalls"):
            cur = self.conn.execute(f"DELETE FROM {table} WHERE ts < ?", (cutoff,))
            removed += cur.rowcount
        self.conn.commit()
        return removed

    def export_messages(self, chat: str | None = None, since: str | None = None) -> Iterator[dict]:
        sql = "SELECT * FROM messages WHERE 1=1"
        args: list[Any] = []
        if chat:
            sql += " AND chat=?"
            args.append(chat)
        if since:
            sql += " AND ts>=?"
            args.append(since)
        sql += " ORDER BY id"
        for row in self.conn.execute(sql, args):
            yield dict(row)

    def stats(self) -> dict:
        out = {}
        for table in ("sessions", "messages", "sends", "replies", "recalls"):
            out[table] = self.conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
        return out
