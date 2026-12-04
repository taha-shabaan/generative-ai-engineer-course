"""LangGraph checkpointing with strict MsgPack enforcement and bounded recursion."""

import os
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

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
