"""WyrdState data models and enumerations.

This module defines the frozen dataclasses and enums that make up the
core vocabulary of the WyrdState system.  Every model is immutable
(frozen=True) so that state changes must go through :class:`WorkingState`
methods, keeping the state machine explicit and auditable.

Enums
-----
- :class:`TodoStatus` — lifecycle status for a todo item
- :class:`Priority` — urgency level for a todo item
- :class:`StorageBackend` — selects the persistence layer
- :class:`StateStatus` — tracks the WorkingState state-machine position

Data models
-----------
- :class:`Todo` — a task with status and priority
- :class:`ContextItem` — a key/value entry in the agent's context window
- :class:`OpenLoop` — an unresolved intention or thought
- :class:`IntentVariable` — captures the agent's last stated intention
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class TodoStatus(enum.Enum):
    """Lifecycle status for a :class:`Todo` item."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Priority(enum.Enum):
    """Urgency level for a :class:`Todo` item."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class StorageBackend(enum.Enum):
    """Selects the persistence layer for :class:`WorkingState`.

    SQLITE
        Full relational store via :mod:`sqlite3`.
    JSON
        Flat-file JSON store suitable for simple deployments.
    """

    SQLITE = "sqlite"
    JSON = "json"


class StateStatus(enum.Enum):
    """Tracks the :class:`WorkingState` state-machine position.

    Transition rules::

        NEW  ──save()──►  LOADED
        LOADED ──modify()──►  DIRTY
        DIRTY   ──save()──►  LOADED
        Any     ──discard()──► NEW
    """

    NEW = "new"
    LOADED = "loaded"
    DIRTY = "dirty"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    """Generate a new UUID4 as a string."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Data models (frozen dataclasses)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Todo:
    """A task tracked by the agent.

    Attributes
    ----------
    id : str
        UUID4 identifier.
    content : str
        Human-readable description of the task.
    status : TodoStatus
        Current lifecycle status.
    priority : Priority
        Urgency level.
    created_at : str
        ISO-8601 timestamp of creation.
    completed_at : Optional[str]
        ISO-8601 timestamp of completion, or ``None``.
    """

    id: str = field(default_factory=_new_id)
    content: str = ""
    status: TodoStatus = TodoStatus.PENDING
    priority: Priority = Priority.MEDIUM
    created_at: str = field(default_factory=_now_iso)
    completed_at: Optional[str] = None


@dataclass(frozen=True)
class ContextItem:
    """A key/value entry in the agent's context window.

    Attributes
    ----------
    id : str
        UUID4 identifier.
    key : str
        Semantic key (e.g. ``"user_goal"``).
    value : Any
        JSON-serializable value.
    metadata : Dict
        Arbitrary metadata attached to the entry.
    created_at : str
        ISO-8601 timestamp of creation.
    """

    id: str = field(default_factory=_new_id)
    key: str = ""
    value: Any = None
    metadata: Dict = field(default_factory=dict)
    created_at: str = field(default_factory=_now_iso)


@dataclass(frozen=True)
class OpenLoop:
    """An unresolved intention, thought, or question.

    Attributes
    ----------
    id : str
        UUID4 identifier.
    description : str
        What is left open / unresolved.
    context : str
        Additional context for resumption.
    created_at : str
        ISO-8601 timestamp of creation.
    resolved_at : Optional[str]
        ISO-8601 timestamp of resolution, or ``None``.
    """

    id: str = field(default_factory=_new_id)
    description: str = ""
    context: str = ""
    created_at: str = field(default_factory=_now_iso)
    resolved_at: Optional[str] = None


@dataclass(frozen=True)
class IntentVariable:
    """Captures the agent's last stated intention.

    Attributes
    ----------
    id : str
        UUID4 identifier.
    intention : str
        The declared intention text.
    timestamp : str
        ISO-8601 timestamp.
    """

    id: str = field(default_factory=_new_id)
    intention: str = ""
    timestamp: str = field(default_factory=_now_iso)