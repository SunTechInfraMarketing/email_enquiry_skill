"""A small local record: which drafts we made, AI usage, and what was done. No email text, names or addresses."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
create table if not exists drafts (draft_id text primary key, thread_id text not null, message_id text not null, content_hash text not null, saved_at real not null);
create table if not exists usage (at real not null, purpose text not null, model text not null, calls integer not null, input_tokens integer not null, output_tokens integer not null, cost_usd real not null);
create table if not exists events (at real not null, event text not null, thread_id text not null, detail text not null);
create index if not exists usage_at on usage(at); create index if not exists events_at on events(at);
"""


class Store:
    def __init__(self, path: Path | str = ":memory:", clock=time.time, keep_days: int = 90):
        self._db = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._lock, self._clock = threading.Lock(), clock
        with self._lock, self._db:
            self._db.executescript(_SCHEMA)
        self.keep(keep_days)

    def _run(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock, self._db:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def keep(self, days: int) -> None:
        """Deletes what is older than this, now and each time something is added."""
        self._keep_days = days
        for t, c in (("usage", "at"), ("events", "at"), ("drafts", "saved_at")):
            self._run(f"delete from {t} where {c} < ?", (self._clock() - days * 86400,))

    def save_draft(self, draft_id: str, thread_id: str, message_id: str, content_hash: str) -> None:
        self._run("insert or replace into drafts values (?,?,?,?,?)", (draft_id, thread_id, message_id, content_hash, self._clock()))

    def draft(self, draft_id: str) -> dict | None:
        return next(iter(self._run("select * from drafts where draft_id=?", (draft_id,))), None)

    def add_usage(self, purpose: str, model: str, calls: int, input_tokens: int, output_tokens: int, cost: float) -> None:
        self._run("insert into usage values (?,?,?,?,?,?,?)", (self._clock(), purpose, model, calls, input_tokens, output_tokens, cost))

    def usage(self, days: int = 30) -> dict:
        row = self._run("select coalesce(sum(calls),0) calls, coalesce(sum(input_tokens),0) input_tokens, coalesce(sum(output_tokens),0) output_tokens, coalesce(sum(cost_usd),0) cost_usd from usage where at >= ?", (self._clock() - days * 86400,))[0]
        return {**row, "cost_usd": round(row["cost_usd"], 4), "days": days}

    def calls_today(self) -> int:
        return self._run("select coalesce(sum(calls),0) n from usage where at >= ?", (self._clock() - 86400,))[0]["n"]

    def log(self, event: str, thread_id: str = "", detail: str = "") -> None:
        self._run("insert into events values (?,?,?,?)", (self._clock(), event, thread_id, detail[:200]))
        self.keep(self._keep_days)

    def events(self, limit: int = 100) -> list[dict]:
        return self._run("select * from events order by at desc limit ?", (limit,))

    def clear(self) -> None:
        for t in ("drafts", "usage", "events"):
            self._run(f"delete from {t}")
