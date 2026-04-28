"""SQLite persistence for balances, RPC checks, and alert history."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional


class Database:
    """Thin wrapper around a SQLite database for ChainWatch state."""

    def __init__(self, path: str | Path = "chainwatch.db") -> None:
        self.path = str(path)
        self._conn: Optional[sqlite3.Connection] = None
        self._ensure_tables()

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.path)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    @contextmanager
    def _cursor(self) -> Generator[sqlite3.Cursor, None, None]:
        conn = self._connect()
        cur = conn.cursor()
        try:
            yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    # ------------------------------------------------------------------
    # Schema
    # ------------------------------------------------------------------

    def _ensure_tables(self) -> None:
        with self._cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS balances (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    address    TEXT    NOT NULL,
                    chain      TEXT    NOT NULL,
                    balance    TEXT    NOT NULL,
                    timestamp  REAL    NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS rpc_checks (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    chain         TEXT    NOT NULL,
                    rpc_url       TEXT    NOT NULL,
                    latency_ms    REAL,
                    block_number  INTEGER,
                    is_healthy    INTEGER NOT NULL DEFAULT 1,
                    error         TEXT,
                    timestamp     REAL    NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    category   TEXT    NOT NULL,
                    chain      TEXT,
                    address    TEXT,
                    message    TEXT    NOT NULL,
                    timestamp  REAL    NOT NULL
                )
                """
            )

    # ------------------------------------------------------------------
    # Balances
    # ------------------------------------------------------------------

    def save_balance(self, address: str, chain: str, balance: str) -> None:
        with self._cursor() as cur:
            cur.execute(
                "INSERT INTO balances (address, chain, balance, timestamp) VALUES (?, ?, ?, ?)",
                (address, chain, balance, time.time()),
            )

    def get_last_balance(self, address: str, chain: str) -> Optional[str]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT balance FROM balances WHERE address=? AND chain=? "
                "ORDER BY timestamp DESC LIMIT 1",
                (address, chain),
            )
            row = cur.fetchone()
            return row["balance"] if row else None

    def get_balance_history(
        self, address: Optional[str] = None, chain: Optional[str] = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM balances"
        params: List[Any] = []
        clauses: List[str] = []
        if address:
            clauses.append("address=?")
            params.append(address)
        if chain:
            clauses.append("chain=?")
            params.append(chain)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        with self._cursor() as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]

    # ------------------------------------------------------------------
    # RPC health
    # ------------------------------------------------------------------

    def save_rpc_check(
        self,
        chain: str,
        rpc_url: str,
        latency_ms: Optional[float],
        block_number: Optional[int],
        is_healthy: bool,
        error: Optional[str] = None,
    ) -> None:
        with self._cursor() as cur:
            cur.execute(
                "INSERT INTO rpc_checks "
                "(chain, rpc_url, latency_ms, block_number, is_healthy, error, timestamp) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (chain, rpc_url, latency_ms, block_number, int(is_healthy), error, time.time()),
            )

    def get_last_rpc_check(self, chain: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM rpc_checks WHERE chain=? ORDER BY timestamp DESC LIMIT 1",
                (chain,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    def save_alert(
        self,
        category: str,
        message: str,
        chain: Optional[str] = None,
        address: Optional[str] = None,
    ) -> None:
        with self._cursor() as cur:
            cur.execute(
                "INSERT INTO alerts (category, chain, address, message, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                (category, chain, address, message, time.time()),
            )

    def get_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM alerts ORDER BY timestamp DESC LIMIT ?", (limit,))
            return [dict(r) for r in cur.fetchall()]

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
