"""SQLite storage (standard library only)."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Dict, List, Optional

VALID_STATUS = {"active", "used", "wasted"}


def db_path() -> str:
    return os.environ.get("SHELFLIFE_DB", "shelflife.db")


@contextmanager
def connect():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'other',
                quantity INTEGER NOT NULL DEFAULT 1,
                purchase_date TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                closed_at TEXT
            )""")


def urgency(days_left: int) -> str:
    if days_left < 0:
        return "expired"
    if days_left <= 2:
        return "urgent"
    if days_left <= 5:
        return "soon"
    return "ok"


def _enrich(row: sqlite3.Row, today: Optional[date] = None) -> Dict:
    today = today or date.today()
    item = dict(row)
    days_left = (date.fromisoformat(item["expiry_date"]) - today).days
    item["days_left"] = days_left
    item["urgency"] = urgency(days_left)
    return item


def add_items(items: List[Dict]) -> List[int]:
    ids = []
    with connect() as conn:
        for it in items:
            cur = conn.execute(
                "INSERT INTO items (name, category, quantity, purchase_date, expiry_date) "
                "VALUES (?, ?, ?, ?, ?)",
                (it["name"], it["category"], it["quantity"], it["purchase_date"], it["expiry_date"]))
            ids.append(cur.lastrowid)
    return ids


def list_items(status: str = "active") -> List[Dict]:
    if status not in VALID_STATUS:
        raise ValueError("status must be one of: active, used, wasted")
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM items WHERE status = ? ORDER BY expiry_date, id", (status,)).fetchall()
    return [_enrich(r) for r in rows]


def set_status(item_id: int, status: str) -> bool:
    if status not in {"used", "wasted"}:
        raise ValueError("status must be used or wasted")
    with connect() as conn:
        cur = conn.execute(
            "UPDATE items SET status = ?, closed_at = ? WHERE id = ? AND status = 'active'",
            (status, date.today().isoformat(), item_id))
        return cur.rowcount > 0


def delete_item(item_id: int) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM items WHERE id = ?", (item_id,)).rowcount > 0


def stats(month: Optional[str] = None) -> Dict:
    month = month or date.today().strftime("%Y-%m")
    with connect() as conn:
        def count(status: str) -> int:
            return conn.execute(
                "SELECT COALESCE(SUM(quantity), 0) FROM items "
                "WHERE status = ? AND closed_at LIKE ?", (status, month + "%")).fetchone()[0]
        used, wasted = count("used"), count("wasted")
    active = list_items("active")
    total = used + wasted
    return {
        "month": month,
        "used": used,
        "wasted": wasted,
        "saved_rate": round(100 * used / total) if total else None,
        "active": len(active),
        "expiring_soon": sum(1 for i in active if 0 <= i["days_left"] <= 5),
        "expired": sum(1 for i in active if i["days_left"] < 0),
    }
