"""WyrdState storage backends.

Two pluggable backends are provided:

- :class:`SQLiteStorage` — primary, uses :mod:`sqlite3`.  Fast,
  queryable, supports WAL mode for concurrent reads.
- :class:`JSONStorage` — fallback, uses flat JSON files.  Portable,
  human-readable, suitable for simple deployments.

Both implement the same :class:`StorageBackendProtocol` interface so
that :class:`WorkingState` can swap backends transparently.

Public API
----------
- :class:`SQLiteStorage`
- :class:`JSONStorage`
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .exceptions import StateNotFoundError, StorageWriteError
from .schema import StorageBackend

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Storage backend protocol (structural typing via duck-typing)
# ---------------------------------------------------------------------------

class StorageBackendProtocol:
    """Minimal interface that every storage backend must implement.

    Methods
    -------
    save(state_id, payload)
        Persist a serialised state dict under *state_id*.
    load(state_id)
        Retrieve a serialised state dict by *state_id*.
    load_latest()
        Retrieve the most recent state dict.
    delete(state_id)
        Remove a state dict from storage.
    list_states()
        Return all stored state IDs ordered by recency.
    """

    def save(self, state_id: str, payload: Dict[str, Any]) -> None:
        raise NotImplementedError

    def load(self, state_id: str) -> Dict[str, Any]:
        raise NotImplementedError

    def load_latest(self) -> Dict[str, Any]:
        raise NotImplementedError

    def delete(self, state_id: str) -> None:
        raise NotImplementedError

    def list_states(self) -> List[str]:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# SQLite backend
# ---------------------------------------------------------------------------

_DEFAULT_DB_NAME = "wyrdstate.db"

_CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS states (
    id          TEXT PRIMARY KEY,
    session_id  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL DEFAULT '',
    schema_version INTEGER NOT NULL DEFAULT 1,
    state_data  TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS todos (
    id          TEXT PRIMARY KEY,
    state_id    TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    content     TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',
    priority    TEXT NOT NULL DEFAULT 'medium',
    created_at  TEXT NOT NULL DEFAULT '',
    completed_at TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS open_loops (
    id          TEXT PRIMARY KEY,
    state_id    TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    description TEXT NOT NULL DEFAULT '',
    context     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '',
    resolved_at TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS intentions (
    id          TEXT PRIMARY KEY,
    state_id    TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    intention   TEXT NOT NULL DEFAULT '',
    timestamp   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS context_entries (
    id          TEXT PRIMARY KEY,
    state_id    TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    key         TEXT NOT NULL DEFAULT '',
    value       TEXT NOT NULL DEFAULT 'null',
    metadata    TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_states_updated ON states(updated_at);
CREATE INDEX IF NOT EXISTS idx_todos_state ON todos(state_id);
CREATE INDEX IF NOT EXISTS idx_open_loops_state ON open_loops(state_id);
CREATE INDEX IF NOT EXISTS idx_intentions_state ON intentions(state_id);
CREATE INDEX IF NOT EXISTS idx_context_entries_state ON context_entries(state_id);
"""


class SQLiteStorage(StorageBackendProtocol):
    """SQLite-backed state storage with WAL mode for concurrent reads.

    Parameters
    ----------
    path : Optional[Path]
        Path to the SQLite database file.  If ``None``, defaults to
        ``~/.wyrdstate/wyrdstate.db``.
    """

    def __init__(self, path: Optional[Path] = None) -> None:
        if path is None:
            path = Path.home() / ".wyrdstate" / _DEFAULT_DB_NAME
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        """Open (or return) a connection with WAL mode enabled."""
        if self._conn is not None:
            return self._conn
        conn = sqlite3.connect(str(self._path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.row_factory = sqlite3.Row
        self._conn = conn
        return conn

    def _init_db(self) -> None:
        """Create tables if they do not exist."""
        conn = self._connect()
        conn.executescript(_CREATE_TABLES_SQL)
        conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def save(self, state_id: str, payload: Dict[str, Any]) -> None:
        """Persist a serialised state dict under *state_id*.

        The payload is stored as a JSON blob in the ``state_data``
        column.  Any existing row with the same ID is replaced.
        """
        conn = self._connect()
        try:
            state_data = json.dumps(payload, ensure_ascii=False)
            session_id = payload.get("session_id", "")
            schema_version = payload.get("schema_version", 1)
            # Use updated_at from payload, or current time
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc).isoformat()
            created_at = payload.get("created_at", now)
            updated_at = now

            conn.execute(
                """INSERT OR REPLACE INTO states
                   (id, session_id, created_at, updated_at, schema_version, state_data)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (state_id, session_id, created_at, updated_at, schema_version, state_data),
            )
            conn.commit()
            logger.debug("Saved state %s to SQLite", state_id)
        except Exception as exc:
            conn.rollback()
            raise StorageWriteError(str(self._path), str(exc)) from exc

    def load(self, state_id: str) -> Dict[str, Any]:
        """Retrieve a serialised state dict by *state_id*.

        Raises
        ------
        StateNotFoundError
            If no state with the given ID exists.
        """
        conn = self._connect()
        row = conn.execute(
            "SELECT state_data FROM states WHERE id = ?", (state_id,)
        ).fetchone()
        if row is None:
            raise StateNotFoundError(state_id)
        return json.loads(row["state_data"])

    def load_latest(self) -> Dict[str, Any]:
        """Retrieve the most recently updated state.

        Raises
        ------
        StateNotFoundError
            If no states exist at all.
        """
        conn = self._connect()
        row = conn.execute(
            "SELECT state_data FROM states ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        if row is None:
            raise StateNotFoundError("", "No states found in storage")
        return json.loads(row["state_data"])

    def delete(self, state_id: str) -> None:
        """Remove a state and its related records from storage."""
        conn = self._connect()
        conn.execute("DELETE FROM states WHERE id = ?", (state_id,))
        conn.commit()
        logger.debug("Deleted state %s from SQLite", state_id)

    def list_states(self) -> List[str]:
        """Return all stored state IDs ordered by recency (newest first)."""
        conn = self._connect()
        rows = conn.execute(
            "SELECT id FROM states ORDER BY updated_at DESC"
        ).fetchall()
        return [row["id"] for row in rows]


# ---------------------------------------------------------------------------
# JSON backend
# ---------------------------------------------------------------------------

class JSONStorage(StorageBackendProtocol):
    """Flat-file JSON storage backend.

    Each state is saved as a separate JSON file in a directory.  This
    backend is suitable for simple deployments or when SQLite is not
    available.

    Parameters
    ----------
    path : Optional[Path]
        Directory for JSON state files.  If ``None``, defaults to
        ``~/.wyrdstate/json/``.
    """

    def __init__(self, path: Optional[Path] = None) -> None:
        if path is None:
            path = Path.home() / ".wyrdstate" / "json"
        self._path = Path(path)
        self._path.mkdir(parents=True, exist_ok=True)

    def _state_path(self, state_id: str) -> Path:
        """Return the file path for a given state ID."""
        return self._path / f"{state_id}.json"

    def _index_path(self) -> Path:
        """Return the path to the index file."""
        return self._path / "_index.json"

    def _read_index(self) -> Dict[str, str]:
        """Read the index mapping state_id → updated_at."""
        idx_path = self._index_path()
        if not idx_path.exists():
            return {}
        try:
            return json.loads(idx_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _write_index(self, index: Dict[str, str]) -> None:
        """Write the index file."""
        self._index_path().write_text(
            json.dumps(index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def save(self, state_id: str, payload: Dict[str, Any]) -> None:
        """Persist a serialised state dict as a JSON file."""
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        payload.setdefault("updated_at", now)

        state_path = self._state_path(state_id)
        try:
            state_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            # Update index
            index = self._read_index()
            index[state_id] = payload["updated_at"]
            self._write_index(index)
            logger.debug("Saved state %s to JSON", state_id)
        except OSError as exc:
            raise StorageWriteError(str(state_path), str(exc)) from exc

    def load(self, state_id: str) -> Dict[str, Any]:
        """Retrieve a serialised state dict by *state_id*."""
        state_path = self._state_path(state_id)
        if not state_path.exists():
            raise StateNotFoundError(state_id)
        try:
            return json.loads(state_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise StateNotFoundError(
                state_id, f"State file corrupted: {exc}"
            ) from exc

    def load_latest(self) -> Dict[str, Any]:
        """Retrieve the most recently updated state."""
        index = self._read_index()
        if not index:
            raise StateNotFoundError("", "No states found in storage")
        latest_id = max(index, key=lambda k: index[k])
        return self.load(latest_id)

    def delete(self, state_id: str) -> None:
        """Remove a state file and its index entry."""
        state_path = self._state_path(state_id)
        if state_path.exists():
            state_path.unlink()
        index = self._read_index()
        index.pop(state_id, None)
        self._write_index(index)
        logger.debug("Deleted state %s from JSON", state_id)

    def list_states(self) -> List[str]:
        """Return all stored state IDs ordered by recency (newest first)."""
        index = self._read_index()
        return sorted(index, key=lambda k: index[k], reverse=True)