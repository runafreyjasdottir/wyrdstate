"""WyrdState — Agent State Serialization & Hot-Resume.

The thread does not break. Weave, don't save. Resume, don't restart.

Public API
----------
- :class:`WorkingState` — the single entry point for state management.
- :class:`WyrdStateConfig` — immutable configuration.
- :class:`StateDiffer` — diff, merge, and patch operations.
- :class:`SelfHealer` — validation, recovery, and migration.
- :class:`SessionLifecycle` — session event hooks.
- Data models: :class:`Todo`, :class:`ContextItem`,
  :class:`OpenLoop`, :class:`IntentVariable`.
- Enums: :class:`TodoStatus`, :class:`Priority`,
  :class:`StorageBackend`, :class:`StateStatus`.
"""

from .core import WorkingState
from .config import WyrdStateConfig
from .diff import StateDiffer
from .recovery import SelfHealer
from .hooks import SessionLifecycle
from .schema import (
    Todo,
    ContextItem,
    OpenLoop,
    IntentVariable,
    TodoStatus,
    Priority,
    StorageBackend,
    StateStatus,
)
from .exceptions import (
    WyrdStateError,
    StateNotFoundError,
    StateCorruptedError,
    SchemaMismatchError,
    StorageWriteError,
    ConcurrentWriteError,
)

__version__ = "0.1.0"
__all__ = [
    "WorkingState",
    "WyrdStateConfig",
    "StateDiffer",
    "SelfHealer",
    "SessionLifecycle",
    "Todo",
    "ContextItem",
    "OpenLoop",
    "IntentVariable",
    "TodoStatus",
    "Priority",
    "StorageBackend",
    "StateStatus",
    "WyrdStateError",
    "StateNotFoundError",
    "StateCorruptedError",
    "SchemaMismatchError",
    "StorageWriteError",
    "ConcurrentWriteError",
]