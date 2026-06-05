from __future__ import annotations

from contextlib import contextmanager
import mysql.connector
from mysql.connector import pooling

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER

_pool: pooling.MySQLConnectionPool | None = None


def server_config() -> dict:
    return {
        "host": DB_HOST,
        "port": DB_PORT,
        "user": DB_USER,
        "password": DB_PASSWORD,
        "autocommit": True,
        "charset": "utf8mb4",
        "use_unicode": True,
    }


def db_config() -> dict:
    cfg = server_config()
    cfg.update({"database": DB_NAME, "autocommit": False})
    return cfg


def ensure_database() -> None:
    conn = mysql.connector.connect(**server_config())
    try:
        cur = conn.cursor()
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        cur.close()
    finally:
        conn.close()


def get_pool() -> pooling.MySQLConnectionPool:
    global _pool
    if _pool is None:
        ensure_database()
        _pool = pooling.MySQLConnectionPool(pool_name="btp_pool", pool_size=8, **db_config())
    return _pool


@contextmanager
def get_connection():
    conn = get_pool().get_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction():
    conn = get_pool().get_connection()
    try:
        conn.start_transaction()
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
