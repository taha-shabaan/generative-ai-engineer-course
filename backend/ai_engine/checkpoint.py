"""LangGraph checkpointing with strict MsgPack enforcement and bounded recursion."""

import atexit
import os
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

STRICT_RECURSION_LIMIT = 15


def ensure_strict_msgpack_env() -> None:
    """Enforce LANGGRAPH_STRICT_MSGPACK=true in process environment."""
    os.environ['LANGGRAPH_STRICT_MSGPACK'] = 'true'


def create_strict_serde() -> JsonPlusSerializer:
    """Create a strict JsonPlusSerializer allowing only safe MsgPack primitives."""
    ensure_strict_msgpack_env()
    return JsonPlusSerializer(allowed_msgpack_modules=None)


def build_checkpointer(conn: Any) -> PostgresSaver:
    """Build a PostgresSaver configured with strict MsgPack serialization."""
    return PostgresSaver(conn, serde=create_strict_serde())


def build_checkpointer_from_url(conn_string: str, *, setup: bool = True) -> PostgresSaver:
    """Open a psycopg ConnectionPool and return a strict MsgPack PostgresSaver."""
    pool = ConnectionPool(
        conninfo=conn_string,
        min_size=1,
        max_size=4,
        kwargs={'autocommit': True, 'prepare_threshold': 0, 'row_factory': dict_row},
        open=False,
    )
    try:
        pool.open(wait=True, timeout=5.0)
        atexit.register(pool.close)
        saver = build_checkpointer(pool)
        if setup:
            saver.setup()
        return saver
    except Exception:
        pool.close()
        raise
