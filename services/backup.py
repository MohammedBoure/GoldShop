from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from config import BACKUP_DIR
from db.connection import get_connection, transaction

TABLES = ["products", "clients", "sales", "sale_items", "payments", "purchase_orders"]


def create_backup(path: str | None = None) -> Path:
    target = Path(path) if path else BACKUP_DIR / f"btp_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    data = {}
    with get_connection() as conn:
        cur = conn.cursor()
        for table in TABLES:
            cur.execute(f"SELECT * FROM {table}")
            cols = [d[0] for d in cur.description]
            data[table] = [dict(zip(cols, map(_json_value, row))) for row in cur.fetchall()]
        cur.close()
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def restore_backup(path: str) -> None:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    with transaction() as conn:
        cur = conn.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for table in reversed(TABLES):
            cur.execute(f"DELETE FROM {table}")
        for table in TABLES:
            for row in data.get(table, []):
                keys = list(row.keys())
                placeholders = ",".join(["%s"] * len(keys))
                cols = ",".join(f"`{k}`" for k in keys)
                cur.execute(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})", [row[k] for k in keys])
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
        cur.close()


def _json_value(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "__float__") and value.__class__.__name__ == "Decimal":
        return float(value)
    return value
