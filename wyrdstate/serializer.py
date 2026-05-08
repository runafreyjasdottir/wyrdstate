"""WyrdState serialization and deserialization.

This module converts in-memory state objects to plain dicts (and back)
so they can be persisted by any storage backend.  Every serialised
payload carries a ``schema_version`` field so that future migrations
can transparently upgrade older data.

Public API
----------
- :func:`to_dict` — serialise a :class:`WorkingState` to a dict.
- :func:`from_dict` — deserialise a dict back into a
  :class:`WorkingState`.
- :func:`migrate` — apply additive schema migrations.
"""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .schema import (
    ContextItem,
    IntentVariable,
    OpenLoop,
    Priority,
    StateStatus,
    StorageBackend,
    Todo,
    TodoStatus,
)
from .config import WyrdStateConfig

if TYPE_CHECKING:
    from .core import WorkingState

# Current schema version — bump this when new migrations are added.
CURRENT_SCHEMA_VERSION: int = 1


# ---------------------------------------------------------------------------
# Model-level helpers
# ---------------------------------------------------------------------------

def _todo_to_dict(todo: Todo) -> Dict[str, Any]:
    """Convert a :class:`Todo` to a JSON-friendly dict."""
    return {
        "id": todo.id,
        "content": todo.content,
        "status": todo.status.value,
        "priority": todo.priority.value,
        "created_at": todo.created_at,
        "completed_at": todo.completed_at,
    }


def _todo_from_dict(data: Dict[str, Any]) -> Todo:
    """Reconstruct a :class:`Todo` from a dict."""
    return Todo(
        id=data.get("id", ""),
        content=data.get("content", ""),
        status=TodoStatus(data.get("status", "pending")),
        priority=Priority(data.get("priority", "medium")),
        created_at=data.get("created_at", ""),
        completed_at=data.get("completed_at"),
    )


def _context_item_to_dict(item: ContextItem) -> Dict[str, Any]:
    """Convert a :class:`ContextItem` to a JSON-friendly dict."""
    return {
        "id": item.id,
        "key": item.key,
        "value": item.value,
        "metadata": item.metadata,
        "created_at": item.created_at,
    }


def _context_item_from_dict(data: Dict[str, Any]) -> ContextItem:
    """Reconstruct a :class:`ContextItem` from a dict."""
    return ContextItem(
        id=data.get("id", ""),
        key=data.get("key", ""),
        value=data.get("value"),
        metadata=data.get("metadata", {}),
        created_at=data.get("created_at", ""),
    )


def _open_loop_to_dict(loop: OpenLoop) -> Dict[str, Any]:
    """Convert an :class:`OpenLoop` to a JSON-friendly dict."""
    return {
        "id": loop.id,
        "description": loop.description,
        "context": loop.context,
        "created_at": loop.created_at,
        "resolved_at": loop.resolved_at,
    }


def _open_loop_from_dict(data: Dict[str, Any]) -> OpenLoop:
    """Reconstruct an :class:`OpenLoop` from a dict."""
    return OpenLoop(
        id=data.get("id", ""),
        description=data.get("description", ""),
        context=data.get("context", ""),
        created_at=data.get("created_at", ""),
        resolved_at=data.get("resolved_at"),
    )


def _intent_to_dict(intent: IntentVariable) -> Dict[str, Any]:
    """Convert an :class:`IntentVariable` to a JSON-friendly dict."""
    return {
        "id": intent.id,
        "intention": intent.intention,
        "timestamp": intent.timestamp,
    }


def _intent_from_dict(data: Dict[str, Any]) -> IntentVariable:
    """Reconstruct an :class:`IntentVariable` from a dict."""
    return IntentVariable(
        id=data.get("id", ""),
        intention=data.get("intention", ""),
        timestamp=data.get("timestamp", ""),
    )


# ---------------------------------------------------------------------------
# Schema version adapters (additive-only migrations)
# ---------------------------------------------------------------------------

_VERSION_ADAPTERS: Dict[int, Any] = {}
"""Maps ``from_version`` → migration callable.

Additive-only: each migration *adds* new default keys but never removes
or renames existing ones.  The migration function takes a payload dict
and returns a new payload dict with the upgraded keys present.
"""


def _migrate_v0_to_v1(data: Dict[str, Any]) -> Dict[str, Any]:
    """Migrate from the implicit v0 (no version key) to v1.

    v1 introduces the ``schema_version`` top-level key and the
    ``state_status`` field.
    """
    data = copy.deepcopy(data)
    data["schema_version"] = 1
    data.setdefault("state_status", StateStatus.NEW.value)
    return data


_VERSION_ADAPTERS[0] = _migrate_v0_to_v1


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def migrate(data: Dict[str, Any], target_version: int = CURRENT_SCHEMA_VERSION) -> Dict[str, Any]:
    """Apply additive schema migrations to bring *data* up to *target_version*.

    Parameters
    ----------
    data : dict
        Raw deserialized payload (may be an older schema version).
    target_version : int
        The version to migrate towards.  Defaults to
        :data:`CURRENT_SCHEMA_VERSION`.

    Returns
    -------
    dict
        The migrated payload.
    """
    data = copy.deepcopy(data)
    current = data.get("schema_version", 0)

    while current < target_version:
        adapter = _VERSION_ADAPTERS.get(current)
        if adapter is None:
            # No adapter — assume data is already compatible.
            data["schema_version"] = current + 1
            current += 1
            continue
        data = adapter(data)
        current = data.get("schema_version", current + 1)

    data["schema_version"] = target_version
    return data


def to_dict(state: "WorkingState") -> Dict[str, Any]:
    """Serialise a :class:`WorkingState` to a dict suitable for JSON storage.

    Parameters
    ----------
    state : WorkingState
        The live state object to serialise.

    Returns
    -------
    dict
        A JSON-friendly dictionary containing the full state.
    """
    return {
        "schema_version": state.config.schema_version,
        "session_id": state.config.session_id,
        "state_status": state.status.value,
        "config": {
            "session_id": state.config.session_id,
            "storage_backend": state.config.storage_backend.value,
            "storage_path": state.config.storage_path,
            "schema_version": state.config.schema_version,
            "auto_save": state.config.auto_save,
            "max_context_entries": state.config.max_context_entries,
        },
        "todos": [_todo_to_dict(t) for t in state.todos],
        "context": [_context_item_to_dict(c) for c in state.context],
        "open_loops": [_open_loop_to_dict(ol) for ol in state.open_loops],
        "intentions": [_intent_to_dict(i) for i in state.intentions],
    }


def from_dict(data: Dict[str, Any]) -> "WorkingState":
    """Deserialise a dict back into a :class:`WorkingState`.

    If the payload carries an older ``schema_version``, additive
    migrations are applied before reconstruction.

    Parameters
    ----------
    data : dict
        A dictionary previously produced by :func:`to_dict`.

    Returns
    -------
    WorkingState
        A fully reconstructed state object.
    """
    # Lazy import to avoid circular dependency.
    from .core import WorkingState

    data = migrate(data, CURRENT_SCHEMA_VERSION)

    config = WyrdStateConfig(
        session_id=data.get("session_id", data.get("config", {}).get("session_id", "")),
        storage_backend=StorageBackend(
            data.get("config", {}).get("storage_backend", "sqlite")
        ),
        storage_path=data.get("config", {}).get("storage_path"),
        schema_version=data.get("schema_version", CURRENT_SCHEMA_VERSION),
        auto_save=data.get("config", {}).get("auto_save", False),
        max_context_entries=data.get("config", {}).get("max_context_entries", 1024),
    )

    todos: List[Todo] = [_todo_from_dict(t) for t in data.get("todos", [])]
    context: List[ContextItem] = [_context_item_from_dict(c) for c in data.get("context", [])]
    open_loops: List[OpenLoop] = [_open_loop_from_dict(ol) for ol in data.get("open_loops", [])]
    intentions: List[IntentVariable] = [_intent_from_dict(i) for i in data.get("intentions", [])]

    status_value = data.get("state_status", StateStatus.NEW.value)
    status = StateStatus(status_value) if isinstance(status_value, str) else StateStatus.NEW

    state = WorkingState(config=config)
    # Restore internal collections directly (bypassing validation is safe
    # here because these objects were already validated on the way in).
    state._todos = todos
    state._context = context
    state._open_loops = open_loops
    state._intentions = intentions
    state._status = status

    return state


def to_json(state: "WorkingState") -> str:
    """Convenience wrapper that serialises to a JSON string."""
    return json.dumps(to_dict(state))


def from_json(text: str) -> "WorkingState":
    """Convenience wrapper that deserialises from a JSON string."""
    return from_dict(json.loads(text))