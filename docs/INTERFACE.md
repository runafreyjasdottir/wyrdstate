# WyrdState — Public Interface Contract

**Author:** Rúnhild Svartdóttir, Architect  
**Date:** 2026-05-08  
**Version:** 0.1.0-draft  
**Status:** Blueprint — Pre-Implementation

---

## 1. Contract Principles

1. **The public API is `core.py` and only `core.py`.** All other modules are internal. Callers import from `wyrdstate` and use `WorkingState` as the single entry point.
2. **No method ever raises a raw `Exception`.** All errors are typed and inherit from `WyrdStateError`.
3. **Every method returns a meaningful value or `None`.** No methods return implicit `None` by falling off the end.
4. **All parameters are typed.** All return types are specified. This is a contract, not a suggestion.
5. **Breaking changes require a new schema version.** The interface is versioned alongside the storage schema.

---

## 2. Imports

```python
# The only import a caller needs:
from wyrdstate import WorkingState, WyrdStateConfig

# Advanced/optional imports:
from wyrdstate import StateDiffer, SelfHealer, SessionLifecycle
from wyrdstate.schema import Todo, ContextItem, OpenLoop, IntentVariable
from wyrdstate.schema import TodoStatus, Priority, StorageBackend, StateStatus
from wyrdstate.exceptions import (
    WyrdStateError,
    StateNotFoundError,
    StateCorruptedError,
    SchemaMismatchError,
    StorageWriteError,
    ConcurrentWriteError,
)
```

---

## 3. Data Types

### 3.1 Primitives

| Type | Definition | Notes |
|------|-----------|-------|
| `StateID` | `str` | UUID4 hexadecimal string, 32 characters (no hyphens) |
| `SessionID` | `str` | UUID4 hexadecimal string, or user-provided identifier |
| `Timestamp` | `str` | ISO 8601 datetime string (e.g., `"2026-05-08T11:28:00Z"`) |

### 3.2 Enumerations

```python
class TodoStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

class Priority(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class StorageBackend(Enum):
    SQLITE = "sqlite"
    JSON = "json"

class StateStatus(Enum):
    NEW = "new"
    LOADED = "loaded"
    DIRTY = "dirty"
```

### 3.3 Data Models

All data models are immutable dataclasses unless otherwise noted.

#### `Todo`

```python
@dataclass(frozen=True)
class Todo:
    id: str                              # UUID4, auto-generated
    content: str                         # Non-empty, max 4096 characters
    status: TodoStatus                   # Default: TodoStatus.PENDING
    priority: Priority                   # Default: Priority.MEDIUM
    created_at: str                      # ISO 8601 timestamp
    completed_at: Optional[str]          # ISO 8601 timestamp, None if not completed
```

**Invariants:**
- `content` must be non-empty after stripping whitespace
- If `status` is `COMPLETED` or `CANCELLED`, `completed_at` must not be `None`
- If `status` is `PENDING` or `IN_PROGRESS`, `completed_at` must be `None`
- `id` is auto-generated; callers never set it manually

#### `ContextItem`

```python
@dataclass(frozen=True)
class ContextItem:
    id: str                              # UUID4, auto-generated
    key: str                             # Non-empty, max 256 characters
    value: Any                            # Must be JSON-serializable
    metadata: Dict[str, Any]             # Default: {}
    created_at: str                      # ISO 8601 timestamp
```

**Invariants:**
- `key` must be non-empty after stripping whitespace
- `value` must be JSON-serializable (str, int, float, bool, None, list, dict)
- `metadata` values must also be JSON-serializable
- Keys are unique within a `WorkingState`; setting an existing key overwrites

#### `OpenLoop`

```python
@dataclass(frozen=True)
class OpenLoop:
    id: str                              # UUID4, auto-generated
    description: str                    # Non-empty, max 4096 characters
    context: str                        # Default: "" (empty string allowed)
    created_at: str                      # ISO 8601 timestamp
    resolved_at: Optional[str]          # ISO 8601 timestamp, None if unresolved
```

**Invariants:**
- `description` must be non-empty after stripping whitespace
- If `resolved_at` is not `None`, the loop is considered resolved

#### `IntentVariable`

```python
@dataclass(frozen=True)
class IntentVariable:
    id: str                              # UUID4, auto-generated
    intention: str                       # Non-empty, max 8192 characters
    timestamp: str                       # ISO 8601 timestamp
```

**Invariants:**
- `intention` must be non-empty after stripping whitespace
- A `WorkingState` retains a history of intentions, but `get_intention()` returns the latest

#### `WyrdStateConfig`

```python
@dataclass(frozen=True)
class WyrdStateConfig:
    storage_path: Path = Path.home() / ".wyrdstate" / "states.db"
    backend: StorageBackend = StorageBackend.SQLITE
    max_history: int = 100              # Range: 1–10000
    retention_days: int = 90             # Range: 1–3650
    schema_version: int = 1             # Must match CURRENT_SCHEMA_VERSION
    auto_save: bool = False
    auto_save_interval: float = 30.0    # Seconds, range: 1.0–3600.0
    compression: bool = False
```

**Invariants:**
- `max_history` must be in [1, 10000]
- `retention_days` must be in [1, 3650]
- `auto_save_interval` must be in [1.0, 3600.0]
- `schema_version` must equal the library's `CURRENT_SCHEMA_VERSION` (validated at runtime)
- Path parent directories are created on first use, not at config construction

---

## 4. Core API — `WorkingState`

`WorkingState` is the single orchestrator. It manages lifecycle, delegates to internal modules, and enforces the state machine.

### 4.1 Construction

```python
class WorkingState:
    def __init__(self, config: WyrdStateConfig = None) -> None:
        """
        Construct a new WorkingState in NEW status.

        Args:
            config: Configuration. If None, uses defaults.
                   The config is deep-copied; mutation of the
                   original after construction has no effect.

        Raises:
            ValueError: If config values are out of range.
        """
```

### 4.2 State Machine Query

```python
    @property
    def status(self) -> StateStatus:
        """Return the current lifecycle status of this WorkingState."""

    @property
    def state_id(self) -> Optional[str]:
        """Return the state ID, or None if not yet saved."""

    @property
    def session_id(self) -> Optional[str]:
        """Return the session ID, or None if not yet saved."""
```

### 4.3 Persistence Operations

```python
    def save(self, session_id: Optional[str] = None) -> str:
        """
        Persist the current state to storage.

        If session_id is None and this is a new state, a UUID4 session_id
        is generated. If session_id is provided on first save, it is used.
        Subsequent saves reuse the same session_id.

        Returns:
            State ID (UUID4 string) of the saved state.

        Raises:
            StorageWriteError: If the storage backend fails to write.
            ConcurrentWriteError: If a concurrent write conflict occurs
                (retry with exponential backoff is attempted internally).

        State transition:
            NEW → LOADED  (first save)
            DIRTY → LOADED  (subsequent saves)

        Side effects:
            - Fires 'on_save' hooks after successful write.
            - Triggers retention cleanup if max_history exceeded.
        """

    @classmethod
    def load(cls, state_id: str, config: WyrdStateConfig = None) -> "WorkingState":
        """
        Load a specific state by its ID.

        Args:
            state_id: The UUID4 state ID to load.
            config: Configuration. If None, uses defaults.

        Returns:
            A WorkingState instance in LOADED status.

        Raises:
            StateNotFoundError: If no state exists with the given ID.
            StateCorruptedError: If the state is corrupted beyond recovery.

        State transition:
            N/A (classmethod — creates new instance in LOADED status)

        Side effects:
            - Fires 'on_load' hooks after successful load.
        """

    @classmethod
    def resume(
        cls,
        state_id: Optional[str] = None,
        session_id: Optional[str] = None,
        config: WyrdStateConfig = None,
    ) -> "WorkingState":
        """
        Resume the most recent state, or a specific state.

        If state_id is provided, loads that specific state.
        If session_id is provided, loads the latest state for that session.
        If neither is provided, loads the overall latest state across
        all sessions.

        On corruption, attempts self-healing via recovery module.
        Returns a best-effort state even if data is partially corrupted.

        Args:
            state_id: Specific state ID to resume. Takes priority.
            session_id: Session ID to find the latest state for.
            config: Configuration. If None, uses defaults.

        Returns:
            A WorkingState instance in LOADED status.

        Raises:
            StateNotFoundError: If no state matches the query and
                no states exist at all.
            StateCorruptedError: Only if corruption is total and
                unrecoverable.

        State transition:
            N/A (classmethod — creates new instance in LOADED status)

        Side effects:
            - Runs validation and recovery if needed.
            - Runs schema migration if payload version differs.
            - Fires 'on_resume' hooks after successful resume.
        """

    def snapshot(self) -> dict:
        """
        Return a deep copy of the current state as a plain dict.

        This is a read-only operation. It does not modify the state
        or transition the state machine.

        Returns:
            A dict with keys:
                schema_version: int
                state_id: Optional[str]
                session_id: Optional[str]
                created_at: Optional[str]
                updated_at: Optional[str]
                todos: List[dict]
                open_loops: List[dict]
                intentions: List[dict]
                context: Dict[str, Any]
                metadata: Dict[str, Any]

        The dict is safe to serialize to JSON, pickle, or pass
        to StateDiffer.diff().
        """

    def discard(self) -> None:
        """
        Discard the current in-memory state and reset to NEW status.

        This does NOT delete the state from persistent storage.
        Use delete() for permanent removal.

        State transition:
            Any → NEW
        """

    def delete(self, state_id: Optional[str] = None) -> None:
        """
        Delete a state from persistent storage.

        If state_id is provided, deletes that specific state.
        If state_id is None, deletes the current state (if saved).

        Args:
            state_id: State ID to delete. If None, deletes current state.

        Raises:
            StateNotFoundError: If the specified state does not exist.
            StorageWriteError: If deletion fails.

        WARNING: This is destructive and irreversible. Use with caution.
        """
```

### 4.4 Todo Operations

```python
    def add_todo(
        self,
        content: str,
        priority: Union[str, Priority] = Priority.MEDIUM,
        status: Union[str, TodoStatus] = TodoStatus.PENDING,
    ) -> str:
        """
        Add a new todo item to the working state.

        Args:
            content: Todo description. Must be non-empty, max 4096 chars.
            priority: Priority level. Accepts Priority enum or string
                     ("low", "medium", "high", "critical").
            status: Initial status. Accepts TodoStatus enum or string.

        Returns:
            The UUID4 ID of the newly created todo.

        Raises:
            ValueError: If content is empty or exceeds max length.
            TypeError: If a saved state is in a read-only operation context.

        State transition:
            LOADED → DIRTY
        """

    def complete_todo(self, todo_id: str) -> None:
        """
        Mark a todo as completed.

        Sets status to COMPLETED and records completed_at timestamp.

        Args:
            todo_id: UUID4 ID of the todo to complete.

        Raises:
            KeyError: If todo_id does not exist in the current state.
            ValueError: If the todo is already CANCELLED.

        State transition:
            LOADED → DIRTY
        """

    def cancel_todo(self, todo_id: str) -> None:
        """
        Mark a todo as cancelled.

        Sets status to CANCELLED and records completed_at timestamp.

        Args:
            todo_id: UUID4 ID of the todo to cancel.

        Raises:
            KeyError: If todo_id does not exist in the current state.
            ValueError: If the todo is already COMPLETED.

        State transition:
            LOADED → DIRTY
        """

    def get_todos(
        self,
        status: Optional[Union[str, TodoStatus]] = None,
        priority: Optional[Union[str, Priority]] = None,
    ) -> List[Todo]:
        """
        Get todos, optionally filtered by status and/or priority.

        Args:
            status: Filter by status. If None, return all.
            priority: Filter by priority. If None, return all.

        Returns:
            List of Todo objects matching the filters.
            Returns an empty list if no matches.
            Order: creation time ascending (oldest first).
        """

    def get_todo(self, todo_id: str) -> Todo:
        """
        Get a specific todo by ID.

        Args:
            todo_id: UUID4 ID of the todo.

        Returns:
            The Todo object.

        Raises:
            KeyError: If todo_id does not exist.
        """
```

### 4.5 Open Loop Operations

```python
    def add_open_loop(
        self,
        description: str,
        context: str = "",
    ) -> str:
        """
        Add a new open loop (unfinished task) to the working state.

        Args:
            description: What is unfinished. Must be non-empty, max 4096 chars.
            context: Additional context. Default: "".

        Returns:
            The UUID4 ID of the newly created open loop.

        Raises:
            ValueError: If description is empty or exceeds max length.

        State transition:
            LOADED → DIRTY
        """

    def resolve_open_loop(self, loop_id: str) -> None:
        """
        Mark an open loop as resolved.

        Sets resolved_at to the current timestamp.

        Args:
            loop_id: UUID4 ID of the open loop to resolve.

        Raises:
            KeyError: If loop_id does not exist in the current state.
            ValueError: If the loop is already resolved.

        State transition:
            LOADED → DIRTY
        """

    def get_open_loops(
        self,
        resolved: Optional[bool] = None,
    ) -> List[OpenLoop]:
        """
        Get open loops, optionally filtered by resolved status.

        Args:
            resolved: If True, return resolved loops only.
                     If False, return unresolved loops only.
                     If None, return all loops.

        Returns:
            List of OpenLoop objects matching the filter.
            Order: creation time ascending (oldest first).
        """

    def get_open_loop(self, loop_id: str) -> OpenLoop:
        """
        Get a specific open loop by ID.

        Args:
            loop_id: UUID4 ID of the open loop.

        Returns:
            The OpenLoop object.

        Raises:
            KeyError: If loop_id does not exist.
        """
```

### 4.6 Intention Operations

```python
    def set_intention(self, intention: str) -> str:
        """
        Set the current intention. Appends to intention history.

        The "current intention" is always the most recent entry.
        Previous intentions are retained for history.

        Args:
            intention: The agent's current goal or focus.
                      Must be non-empty, max 8192 chars.

        Returns:
            The UUID4 ID of the newly created intention entry.

        Raises:
            ValueError: If intention is empty or exceeds max length.

        State transition:
            LOADED → DIRTY
        """

    def get_intention(self) -> Optional[str]:
        """
        Get the current (most recent) intention.

        Returns:
            The intention string, or None if no intentions exist.
        """

    def get_intention_history(self, limit: int = 10) -> List[IntentVariable]:
        """
        Get the intention history, most recent first.

        Args:
            limit: Maximum number of history entries to return. Default: 10.

        Returns:
            List of IntentVariable objects, most recent first.
        """
```

### 4.7 Context Operations

```python
    def set_context(self, key: str, value: Any, metadata: Optional[Dict[str, Any]] = None) -> None:
        """
        Set a context key-value pair. Overwrites if key already exists.

        Args:
            key: Context key. Must be non-empty, max 256 chars.
            value: Context value. Must be JSON-serializable.
            metadata: Optional metadata dict. Values must be JSON-serializable.

        Raises:
            ValueError: If key is empty or exceeds max length.
            TypeError: If value or metadata values are not JSON-serializable.

        State transition:
            LOADED → DIRTY
        """

    def get_context(self, key: str, default: Any = None) -> Any:
        """
        Get a context value by key.

        Args:
            key: Context key to look up.
            default: Value returned if key does not exist. Default: None.

        Returns:
            The context value, or default if key not found.
        """

    def get_context_item(self, key: str) -> ContextItem:
        """
        Get the full ContextItem (including metadata) for a key.

        Args:
            key: Context key to look up.

        Returns:
            The ContextItem object.

        Raises:
            KeyError: If key does not exist in context.
        """

    def get_all_context(self) -> Dict[str, Any]:
        """
        Get all context key-value pairs as a plain dict.

        Returns:
            Dict mapping context keys to their values.
            Does not include metadata. Use get_context_item() for metadata.
        """

    def delete_context(self, key: str) -> None:
        """
        Delete a context entry by key.

        Args:
            key: Context key to delete.

        Raises:
            KeyError: If key does not exist in context.

        State transition:
            LOADED → DIRTY
        """
```

### 4.8 Cleanup Operations

```python
    @classmethod
    def cleanup(
        cls,
        config: WyrdStateConfig = None,
        session_id: Optional[str] = None,
    ) -> int:
        """
        Clean up expired and excess states from storage.

        Deletes states older than config.retention_days and
        trims states per session to config.max_history.

        Args:
            config: Configuration. If None, uses defaults.
            session_id: If provided, only clean up states for this session.
                       If None, clean up all sessions.

        Returns:
            Number of states deleted.
        """
```

---

## 5. Diff & Merge API — `StateDiffer`

```python
class StateDiffer:
    """State comparison, merge, and patch operations."""

    @staticmethod
    def diff(
        state_a: Union["WorkingState", dict],
        state_b: Union["WorkingState", dict],
    ) -> "StateDiff":
        """
        Compute the difference between two states.

        Args:
            state_a: Base state (WorkingState or snapshot dict).
            state_b: Comparison state (WorkingState or snapshot dict).

        Returns:
            StateDiff object containing:
                added_todos: List[Todo]
                removed_todos: List[Todo]
                modified_todos: List[TodoDiff]     (same ID, different fields)
                added_loops: List[OpenLoop]
                removed_loops: List[OpenLoop]
                modified_loops: List[LoopDiff]
                added_intentions: List[IntentVariable]
                context_diffs: Dict[str, ContextDiff]  (added, removed, changed)
                intention_diff: Optional[str]          (None if same)

        Notes:
            - Comparison is by ID for todos/loops, by key for context.
            - Order of state_a and state_b matters: diff(A, B) != diff(B, A).
            - state_b is always "the new version".
        """

    @staticmethod
    def merge(
        state_a: Union["WorkingState", dict],
        state_b: Union["WorkingState", dict],
    ) -> "WorkingState":
        """
        Merge two states using deterministic conflict resolution.

        Conflict resolution rules:
            - Todos: COMPLETED beats PENDING. Same ID with different
              content: state_b wins (recency).
            - Open loops: Resolved beats unresolved. Same ID with
              different description: state_b wins.
            - Context: state_b's value always wins on key conflict.
            - Intention: state_b's intention always wins (most recent).

        Args:
            state_a: First state (WorkingState or snapshot dict).
            state_b: Second state (WorkingState or snapshot dict).

        Returns:
            A new WorkingState containing the merged result.
            Neither input state is modified.

        Raises:
            TypeError: If inputs are not WorkingState or snapshot dicts.
        """

    @staticmethod
    def patch(
        state: Union["WorkingState", dict],
        diff: "StateDiff",
    ) -> "WorkingState":
        """
        Apply a diff to a state, producing a new state.

        Args:
            state: Base state (WorkingState or snapshot dict).
            diff: StateDiff to apply (from a previous diff() call).

        Returns:
            A new WorkingState with the diff applied.
            The input state is not modified.

        Raises:
            TypeError: If inputs are not of the expected types.
        """
```

### `StateDiff` Data Type

```python
@dataclass(frozen=True)
class TodoDiff:
    id: str
    field: str               # Which field changed
    value_a: Any             # Value in state_a
    value_b: Any             # Value in state_b

@dataclass(frozen=True)
class LoopDiff:
    id: str
    field: str
    value_a: Any
    value_b: Any

@dataclass(frozen=True)
class ContextDiff:
    key: str
    change_type: str         # "added", "removed", "changed"
    value_a: Optional[Any]   # None if added
    value_b: Optional[Any]   # None if removed

@dataclass(frozen=True)
class StateDiff:
    added_todos: List[Todo]
    removed_todos: List[Todo]
    modified_todos: List[TodoDiff]
    added_loops: List[OpenLoop]
    removed_loops: List[OpenLoop]
    modified_loops: List[LoopDiff]
    added_intentions: List[IntentVariable]
    context_diffs: Dict[str, ContextDiff]
    intention_diff: Optional[str]
```

---

## 6. Self-Healing API — `SelfHealer`

```python
class SelfHealer:
    """Validate and recover from corrupted state data."""

    def __init__(self, config: WyrdStateConfig = None) -> None:
        """
        Initialize SelfHealer with configuration.

        Args:
            config: Configuration. If None, uses defaults.
        """

    def validate(
        self,
        state_id: str,
    ) -> "ValidationResult":
        """
        Validate a stored state for integrity and schema compliance.

        Checks (in order):
            1. Schema version is valid and current (or migratable)
            2. Required top-level fields are present
            3. All field types match schema definitions
            4. Referential integrity (all foreign keys resolve)
            5. Timestamp sanity (updated_at >= created_at, etc.)
            6. Uniqueness (no duplicate IDs within the same state)

        Args:
            state_id: The UUID4 state ID to validate.

        Returns:
            ValidationResult with:
                valid: bool
                errors: List[ValidationError]  (empty if valid)
                warnings: List[str]  (non-fatal issues)

        Raises:
            StateNotFoundError: If the state_id does not exist.
        """

    def recover(
        self,
        state_id: str,
    ) -> "WorkingState":
        """
        Attempt to recover a corrupted state.

        Applies a graduated recovery strategy:
            1. Fill missing optional fields with defaults
            2. Attempt schema migration if version mismatch
            3. Reconstruct from state_data blob if related rows are missing
            4. Parse partial data if JSON blob is truncated
            5. Return empty WorkingState with error metadata if all else fails

        NEVER raises StateCorruptedError. Always returns something.

        Args:
            state_id: The UUID4 state ID to recover.

        Returns:
            A WorkingState instance. May be partial or empty if
            recovery is limited. Check state.metadata['recovery_notes']
            for details on what was recovered.

        Raises:
            StateNotFoundError: If the state_id does not exist at all.
        """

    def migrate(
        self,
        state_id: str,
        target_version: Optional[int] = None,
    ) -> str:
        """
        Migrate a stored state to a target schema version.

        Applies adapter chain sequentially. Creates a new state with
        the migrated data; does NOT modify the original state.

        Args:
            state_id: The UUID4 state ID to migrate.
            target_version: Schema version to migrate to.
                          If None, migrates to CURRENT_SCHEMA_VERSION.

        Returns:
            The state_id of the newly created migrated state.
            The original state is preserved unchanged.

        Raises:
            StateNotFoundError: If state_id does not exist.
            SchemaMismatchError: If migration is impossible
                (e.g., target version is lower than current).
        """
```

### `ValidationResult` Data Type

```python
@dataclass(frozen=True)
class ValidationError:
    field: str               # Which field failed validation
    message: str             # Human-readable error description
    severity: str            # "error" or "warning"
    value: Optional[Any]     # The invalid value (None if missing)

@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: List[ValidationError]
    warnings: List[str]
```

---

## 7. Lifecycle Hooks API — `SessionLifecycle`

```python
class SessionLifecycle:
    """Callback registry for state lifecycle events."""

    def register(self, event: str, callback: Callable) -> None:
        """
        Register a callback for a lifecycle event.

        Args:
            event: One of: 'on_save', 'on_load', 'on_resume', 'on_discard', 'on_error'
            callback: Callable with signature (event: str, state: WorkingState, **kwargs) -> None
                     Must not raise exceptions. Failures are logged and swallowed.

        Raises:
            ValueError: If event is not a recognized event name.
            TypeError: If callback is not callable.
        """

    def unregister(self, event: str, callback: Callable) -> None:
        """
        Remove a previously registered callback.

        Args:
            event: The event name.
            callback: The exact callback function to remove
                     (must be the same object, not just the same name).

        Raises:
            ValueError: If event is not recognized.
            KeyError: If the callback is not registered for this event.
        """

    def fire(self, event: str, state: "WorkingState", **kwargs) -> None:
        """
        Fire all callbacks registered for an event.

        Callbacks are executed in registration order.
        If a callback raises an exception, it is logged and
        execution continues to the next callback.

        This method is called internally by WorkingState and
        should not be called directly by users.

        Args:
            event: The event name.
            state: The WorkingState instance.
            **kwargs: Additional keyword arguments for callbacks.
        """
```

---

## 8. Exception Hierarchy

```python
class WyrdStateError(Exception):
    """Base exception for all WyrdState errors."""
    pass

class StateNotFoundError(WyrdStateError):
    """Raised when a state ID does not exist in storage."""
    def __init__(self, state_id: str) -> None:
        self.state_id = state_id
        super().__init__(f"State not found: {state_id}")

class StateCorruptedError(WyrdStateError):
    """Raised when state data is corrupted beyond recovery."""
    def __init__(self, state_id: str, details: str) -> None:
        self.state_id = state_id
        self.details = details
        super().__init__(f"State corrupted: {state_id} — {details}")

class SchemaMismatchError(WyrdStateError):
    """Raised when schema migration is impossible."""
    def __init__(self, current_version: int, target_version: int) -> None:
        self.current_version = current_version
        self.target_version = target_version
        super().__init__(
            f"Cannot migrate from schema v{current_version} to v{target_version}"
        )

class StorageWriteError(WyrdStateError):
    """Raised when a write operation fails."""
    def __init__(self, path: str, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Storage write failed: {path} — {reason}")

class ConcurrentWriteError(WyrdStateError):
    """Raised when a concurrent write conflict occurs."""
    def __init__(self, state_id: str) -> None:
        self.state_id = state_id
        super().__init__(f"Concurrent write conflict: {state_id}")
```

---

## 9. Thread Safety Contract

| Operation | Thread Safe? | Notes |
|-----------|-------------|-------|
| `WorkingState()` construction | Yes | No shared state |
| `save()` | Per-instance | Each instance has its own connection |
| `load()` | Yes | Read-only, uses WAL |
| `resume()` | Yes | Read-only, uses WAL |
| `add_todo()` etc. | Per-instance | Modifications are in-memory only |
| `StateDiffer.diff()` | Yes | Pure computation, no side effects |
| `SelfHealer.recover()` | Yes | Creates new state; does not modify original |
| `SessionLifecycle.register()` | No | Register hooks before sharing across threads |

**Rule of thumb:** One `WorkingState` instance per thread. The database is the coordination point.

---

## 10. Version Compatibility

| Schema Version | Library Version | Changes |
|---------------|-----------------|---------|
| 0 | 0.0.1 (dev) | Initial prototype (no migration path) |
| 1 | 0.1.0 | First stable schema. All tables as documented. |

**Compatibility guarantee:** A library with schema version N can always load data from schema version ≤ N. Forward compatibility (loading vN+1 data with vN library) is NOT guaranteed.

---

## 11. Usage Examples

### Basic Save/Resume Cycle

```python
from wyrdstate import WorkingState, WyrdStateConfig

# Session start — resume from last state
state = WorkingState.resume(session_id="my-agent-session")

# Work
state.add_todo("Process incoming emails", priority="high")
state.add_open_loop("Waiting for deploy approval")
state.set_intention("Clear inbox before standup")
state.set_context("last_email_count", 42)

# Session end — save state
state_id = state.save()
print(f"State saved: {state_id}")
```

### Self-Healing on Corruption

```python
from wyrdstate import SelfHealer, WyrdStateConfig

healer = SelfHealer()
result = healer.validate("abc123")
if not result.valid:
    print(f"Corruption detected: {result.errors}")
    state = healer.recover("abc123")
    # Check what was recovered
    notes = state.get_context("_recovery_notes", [])
    print(f"Recovery notes: {notes}")
```

### Diff and Merge

```python
from wyrdstate import StateDiffer

# Two agent branches diverged
state_a = WorkingState.load("branch-a-id")
state_b = WorkingState.load("branch-b-id")

# Compute diff
diff = StateDiffer.diff(state_a, state_b)

# Merge deterministically
merged = StateDiffer.merge(state_a, state_b)
merged.save(session_id="merged-session")
```

### Hook Registration

```python
from wyrdstate import WorkingState, SessionLifecycle

lifecycle = SessionLifecycle()

def audit_log(event, state, **kwargs):
    print(f"[{event}] State {state.state_id} at {state.get_context('_timestamp')}")

lifecycle.register('on_save', audit_log)
lifecycle.register('on_resume', audit_log)

config = WyrdStateConfig()  # hooks can be injected via config
state = WorkingState(config=config)
```

### Configuration

```python
from wyrdstate import WyrdStateConfig
from wyrdstate.schema import StorageBackend

config = WyrdStateConfig(
    storage_path=Path("/data/agent-states.db"),
    backend=StorageBackend.SQLITE,
    max_history=50,
    retention_days=30,
    auto_save=True,
    auto_save_interval=60.0,
)

state = WorkingState(config=config)
```

---

*This interface contract is the single source of truth for the public API. Any code that does not conform to the signatures, types, and behaviors defined here is non-conforming and must be corrected before merge.*