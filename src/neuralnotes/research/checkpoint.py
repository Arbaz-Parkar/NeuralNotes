"""Lazy PostgreSQL checkpoint lifecycle for research workflows."""

import os
from threading import Lock

# LangGraph reads this security setting when its serializer module is imported.
os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy.engine import make_url


class ResearchCheckpointManager:
    """Open and initialize one LangGraph PostgreSQL saver on first use."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._lock = Lock()
        self._pool: ConnectionPool | None = None
        self._saver: PostgresSaver | None = None

    def get(self) -> PostgresSaver:
        """Return the initialized saver, opening its pool exactly once."""
        with self._lock:
            if self._saver is None:
                url = make_url(self._database_url).set(drivername="postgresql")
                pool = ConnectionPool(
                    conninfo=url.render_as_string(hide_password=False),
                    min_size=1,
                    max_size=5,
                    kwargs={
                        "autocommit": True,
                        "prepare_threshold": 0,
                        "row_factory": dict_row,
                    },
                    open=False,
                )
                try:
                    pool.open(wait=True)
                    saver = PostgresSaver(pool)
                    saver.setup()
                except Exception:
                    pool.close()
                    raise
                self._pool = pool
                self._saver = saver
            return self._saver

    def close(self) -> None:
        """Close the connection pool if the saver was opened."""
        with self._lock:
            if self._pool is not None:
                self._pool.close()
                self._pool = None
                self._saver = None
