"""Idempotency + issuance records (SQLite).

Tables:
  pings      (sale_id, resource_name) — dedup key; a refund carries the same
             sale_id as its sale, so BOTH fields form the key.
  issuances  sale_id -> api_key, email, tier, issued_at, subscription_id.
"""
import sqlite3
import time

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pings (
  sale_id TEXT NOT NULL,
  resource_name TEXT NOT NULL,
  received_at REAL NOT NULL,
  PRIMARY KEY (sale_id, resource_name)
);
CREATE TABLE IF NOT EXISTS issuances (
  sale_id TEXT PRIMARY KEY,
  api_key TEXT NOT NULL,
  token TEXT NOT NULL,
  email TEXT NOT NULL,
  tier TEXT NOT NULL,
  issued_at REAL NOT NULL,
  subscription_id TEXT
);
"""


class Store:
    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(_SCHEMA)

    def seen_ping(self, sale_id: str, resource_name: str) -> bool:
        """Atomically record the ping. Returns True if already seen."""
        cur = self._db.execute(
            "INSERT OR IGNORE INTO pings (sale_id, resource_name, received_at)"
            " VALUES (?, ?, ?)",
            (sale_id, resource_name, time.time()),
        )
        self._db.commit()
        return cur.rowcount == 0

    def record_issuance(self, sale_id: str, api_key: str, token: str, email: str,
                        tier: str, subscription_id: str | None = None):
        self._db.execute(
            "INSERT OR REPLACE INTO issuances"
            " (sale_id, api_key, token, email, tier, issued_at, subscription_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sale_id, api_key, token, email, tier, time.time(), subscription_id),
        )
        self._db.commit()

    def key_for_sale(self, sale_id: str) -> dict | None:
        row = self._db.execute(
            "SELECT api_key, token, email, tier, subscription_id FROM issuances"
            " WHERE sale_id = ?",
            (sale_id,),
        ).fetchone()
        if not row:
            return None
        return {"api_key": row[0], "token": row[1], "email": row[2],
                "tier": row[3], "subscription_id": row[4]}
