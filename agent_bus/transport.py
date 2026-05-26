from __future__ import annotations

import sqlite3
import threading
import time
from abc import ABC, abstractmethod
from queue import Empty, Queue
from typing import Optional

from .models import MessageEnvelope


class Transport(ABC):
    @abstractmethod
    def send(self, envelope: MessageEnvelope) -> None: ...

    @abstractmethod
    def receive(self, timeout: float = 0.1) -> Optional[MessageEnvelope]: ...

    @abstractmethod
    def close(self) -> None: ...

    def register_target(self, name: str) -> None:
        """Register this transport instance to receive messages addressed to `name`."""

    def unregister_target(self, name: str) -> None:
        """Stop this transport instance from receiving messages addressed to `name`."""


class InProcessTransport(Transport):
    """Thread-safe in-memory queue. Only works within a single process."""

    def __init__(self) -> None:
        self._queue: Queue[MessageEnvelope] = Queue()

    def send(self, envelope: MessageEnvelope) -> None:
        self._queue.put(envelope)

    def receive(self, timeout: float = 0.1) -> Optional[MessageEnvelope]:
        try:
            return self._queue.get(timeout=timeout)
        except Empty:
            return None

    def close(self) -> None:
        pass


class SQLiteTransport(Transport):
    """
    SQLite-backed persistent queue for cross-process delivery on the same host.

    Multiple processes open the same db_path; each instance fetches only messages
    addressed to its registered targets, so exact-target delivery is guaranteed
    without a separate broker process.  WAL mode allows concurrent readers and
    writers without blocking.
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        self._db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._targets: set[str] = set()
        self._init_db()

    def _init_db(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_from TEXT NOT NULL,
                    message_to   TEXT NOT NULL,
                    message      TEXT NOT NULL,
                    delivered    INTEGER DEFAULT 0
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_msg_target_delivered "
                "ON messages (message_to, delivered)"
            )
            self._conn.commit()

    def register_target(self, name: str) -> None:
        with self._lock:
            self._targets.add(name)

    def unregister_target(self, name: str) -> None:
        with self._lock:
            self._targets.discard(name)

    def send(self, envelope: MessageEnvelope) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (message_from, message_to, message) VALUES (?, ?, ?)",
                (envelope.message_from, envelope.message_to, envelope.message),
            )
            self._conn.commit()

    def receive(self, timeout: float = 0.1) -> Optional[MessageEnvelope]:
        with self._lock:
            if not self._targets:
                pass  # fall through to sleep
            else:
                targets = tuple(self._targets)
                placeholders = ",".join("?" * len(targets))
                row = self._conn.execute(
                    f"SELECT id, message_from, message_to, message "
                    f"FROM messages WHERE delivered=0 AND message_to IN ({placeholders}) "
                    f"ORDER BY id LIMIT 1",
                    targets,
                ).fetchone()
                if row is not None:
                    row_id, msg_from, msg_to, msg = row
                    self._conn.execute(
                        "UPDATE messages SET delivered=1 WHERE id=?", (row_id,)
                    )
                    self._conn.commit()
                    return MessageEnvelope(
                        message_from=msg_from, message_to=msg_to, message=msg
                    )
        # No message found (or no targets registered): yield the CPU.
        time.sleep(timeout)
        return None

    def purge_delivered(self) -> int:
        """Delete all delivered messages; returns the count removed."""
        with self._lock:
            cursor = self._conn.execute("DELETE FROM messages WHERE delivered=1")
            self._conn.commit()
            return cursor.rowcount

    def close(self) -> None:
        self._conn.close()
