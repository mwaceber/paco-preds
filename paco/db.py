"""Small synchronous connection pool used by the read-only HTTP service."""
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from .paths import dsn

def pool():
    return ConnectionPool(dsn(), min_size=1, max_size=8, timeout=5, open=False,
                          kwargs={"row_factory": dict_row, "options": "-c statement_timeout=10000 -c default_transaction_read_only=on -c timezone=UTC"})

def rows(conn, sql, params=()):
    return conn.execute(sql, params).fetchall()

def one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()
