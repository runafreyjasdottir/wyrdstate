# WyrdState — System Architecture

**Author:** Rúnhild Svartdóttir, Architect  
**Date:** 2026-05-08  
**Version:** 0.1.0-draft  
**Status:** Blueprint — Pre-Implementation

---

## 1. Design Philosophy

WyrdState is built on four immutable principles:

1. **Minimal Surface Area.** Only stdlib + `sqlite3`. No ORM, no network layer, no plugin ecosystem. The library does one thing — serialize and resume agent state — and refuses scope creep.
2. **Self-Healing Over Perfection.** The system assumes failures will happen. Corrupted files, partial writes, version mismatches — recovery is not an afterthought, it is a first-class pathway.
3. **Additive Evolution.** Schema migrations add columns and tables; they never remove them. Bug fixes add guards; they never silently change semantics. State is append-mostly.
4. **Boundary Discipline.** Every module owns its domain. No cross-boundary reaching into private internals. The public API is narrow by design.

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      Caller (Agent)                      │
│                                                          │
│   session_start ──→ WorkingState.resume()               │
│   session_end   ──→ WorkingState.save()                  │
│   mid-session   ──→ add_todo / set_context / etc.        │
└──────────┬──────────────────────────────────┬───────────┘
           │                                   │
           ▼                                   ▼
┌──────────────────────┐          ┌─────────────────────┐
│     core.py          │         │      hooks.py        │
│  WorkingState        │         │  SessionLifecycle    │
│  (orchestrator)      │         │  (callback registry) │
└──────┬───┬───┬───────┘          └──────────┬──────────┘
       │   │   │                              │
  ┌────┘   │   └─────┐                        │
  ▼        ▼         ▼                        │
┌──────┐ ┌──────┐ ┌──────────┐                │
│schema│ │diff  │ │serializer│                │
│.py   │ │.py   │ │.py       │                │
└──┬───┘ └──┬───┘ └────┬─────┘                │
   │        │          │                       │
   ▼        ▼          ▼                       │
┌─────────────────────────────────┐            │
│         storage.py              │            │
│  (SQLiteStorage / JSONStorage)  │◄───────────┘
│  (pluggable backend registry)   │   (hooks fire on lifecycle)
└──────────────┬──────────────────┘
               │
       ┌───────┴────────┐
       ▼                ▼
┌─────────────┐  ┌─────────────┐
│  recovery.py │  │  config.py  │
│  SelfHealer  │  │ WyrdState   │
│  (validate,  │  │ Config      │
│   migrate,   │  │ (dataclass) │
│   recover)   │  │             │
└─────────────┘  └─────────────┘
```

### Data Flow: Save Path

```
WorkingState.save()
  ├── serializer.to_dict(working_state)     # → dict with schema_version
  ├── serializer.adapt_output(dict)          # → versioned payload
  ├── storage.save(state_id, payload)        # → write to backend
  ├── hooks.fire('on_save', state)          # → notify listeners
  └── return state_id: str
```

### Data Flow: Load Path

```
WorkingState.resume(state_id)
  ├── storage.load(state_id)                # → raw payload
  ├── recovery.validate(payload)            # → ValidationResult
  │     └── if invalid → recovery.recover() # → best-effort WorkingState
  ├── serializer.adapt_input(payload)        # → migrate to current schema
  ├── serializer.from_dict(dict)             # → WorkingState
  ├── hooks.fire('on_resume', state)         # → notify listeners
  └── return WorkingState
```

---

## 3. Module Decomposition

### 3.1 `core.py` — The Orchestrator

**Responsibility:** Owns the `WorkingState` object. Coordinates save/load/resume lifecycle. Delegates serialization to `serializer.py`, persistence to `storage.py`, and recovery to `recovery.py`.

**Key invariants:**
- `WorkingState` is always in one of three states: `NEW`, `LOADED`, `DIRTY`
- A `save()` call transitions `DIRTY` → `LOADED` and returns a state ID
- A `resume()` call transitions any state → `LOADED`
- Modifications (add_todo, set_context, etc.) transition `LOADED` → `DIRTY`
- No direct access to storage from the caller; everything goes through `WorkingState`

**State machine:**

```
  NEW ──save()──→ LOADED
  NEW ──resume()──→ LOADED
  LOADED ──add_todo()──→ DIRTY
  DIRTY ──save()──→ LOADED
  DIRTY ──snapshot()──→ DIRTY  (no state change)
  Any ──discard()──→ NEW
```

### 3.2 `schema.py` — Data Models

**Responsibility:** Defines all value objects as immutable dataclasses. No business logic — pure data holders with `__post_init__` validation only.

**Models:**

| Dataclass | Fields | Notes |
|-----------|--------|-------|
| `Todo` | `id: str`, `content: str`, `status: TodoStatus`, `priority: Priority`, `created_at: datetime`, `completed_at: Optional[datetime]` | `TodoStatus` is enum: PENDING, IN_PROGRESS, COMPLETED, CANCELLED |
| `ContextItem` | `id: str`, `key: str`, `value: Any`, `metadata: Dict[str, Any]`, `created_at: datetime` | `value` is JSON-serializable |
| `OpenLoop` | `id: str`, `description: str`, `context: str`, `created_at: datetime`, `resolved_at: Optional[datetime]` | Unresolved loops have `resolved_at = None` |
| `IntentVariable` | `id: str`, `intention: str`, `timestamp: datetime` | Single latest intention per state; table stores history |
| `WyrdStateConfig` | `storage_path: Path`, `backend: StorageBackend`, `max_history: int`, `retention_days: int`, `schema_version: int`, `auto_save: bool` | Default backend is SQLITE |

**Enums:**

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

**ID generation:** All IDs are UUID4 strings. No sequential integers exposed to callers. This prevents correlation attacks and simplifies merge operations.

### 3.3 `storage.py` — Storage Backends

**Responsibility:** Persistence layer. SQLite is primary; JSON is fallback. Callers never touch raw SQL or files.

**Design pattern:** Strategy with registry. `StorageBackend` enum selects backend at config time. New backends register via `register_backend(name, factory)`.

#### 3.3.1 SQLite Storage

**Connection management:**
- One connection per `WorkingState` instance, opened lazily on first write
- `WAL` journal mode for concurrent reads during writes
- Thread-safe: each `WorkingState` creates its own connection; cross-thread access uses `threading.local`
- Connections closed explicitly via `close()` or implicitly via `__del__`

**Schema (current version: 1):**

```sql
CREATE TABLE IF NOT EXISTS _meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS states (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL,
    created_at      TEXT NOT NULL,  -- ISO 8601
    updated_at      TEXT NOT NULL,  -- ISO 8601
    schema_version  INTEGER NOT NULL DEFAULT 1,
    state_data      TEXT NOT NULL   -- JSON blob
);

CREATE TABLE IF NOT EXISTS todos (
    id            TEXT PRIMARY KEY,
    state_id      TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    content       TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    priority      TEXT NOT NULL DEFAULT 'medium',
    created_at    TEXT NOT NULL,
    completed_at  TEXT
);

CREATE TABLE IF NOT EXISTS open_loops (
    id            TEXT PRIMARY KEY,
    state_id      TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    description   TEXT NOT NULL,
    context       TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    resolved_at   TEXT
);

CREATE TABLE IF NOT EXISTS intentions (
    id          TEXT PRIMARY KEY,
    state_id    TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    intention   TEXT NOT NULL,
    timestamp   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS context_entries (
    id          TEXT PRIMARY KEY,
    state_id    TEXT NOT NULL REFERENCES states(id) ON DELETE CASCADE,
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,   -- JSON-encoded
    metadata    TEXT NOT NULL DEFAULT '{}',  -- JSON-encoded
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_states_session ON states(session_id);
CREATE INDEX IF NOT EXISTS idx_todos_state ON todos(state_id);
CREATE INDEX IF NOT EXISTS idx_open_loops_state ON open_loops(state_id);
CREATE INDEX IF NOT EXISTS idx_intentions_state ON intentions(state_id);
CREATE INDEX IF NOT EXISTS idx_context_entries_state ON context_entries(state_id);
CREATE INDEX IF NOT EXISTS idx_context_entries_key ON context_entries(key);
```

**Write pattern:** All writes are transactional. A `save()` call batches all inserts into a single transaction. No partial writes are possible.

**Read pattern:** A `load()` reads state_data blob first, then hydrates related tables. If blob matches related rows, proceed. If mismatch, self-healer takes over.

#### 3.3.2 JSON Storage

**For environments where SQLite is unavailable or undesirable.**

**File layout:**

```
{storage_path}/
├── states/
│   └── {state_id}.json
├── sessions/
│   └── {session_id}  → symlink or pointer file to latest state_id
└── meta.json
```

**State file format:**

```json
{
  "schema_version": 1,
  "id": "uuid",
  "session_id": "uuid",
  "created_at": "2026-05-08T11:28:00Z",
  "updated_at": "2026-05-08T11:28:00Z",
  "state_data": { ... },
  "todos": [ ... ],
  "open_loops": [ ... ],
  "intentions": [ ... ],
  "context_entries": [ ... ]
}
```

**Atomic writes:** JSON files are written to a `.tmp` file first, then atomically renamed. If the rename fails, the `.tmp` file is cleaned up on next `recover()`.

### 3.4 `serializer.py` — Serialization Engine

**Responsibility:** Convert between `WorkingState` objects and plain dicts. Apply version adapters for forward/backward compatibility.

**Process:**

```
to_dict(WorkingState) → raw_dict → adapt_output(raw_dict) → versioned_payload
from_dict(dict) → adapt_input(dict) → migrated_dict → WorkingState
```

**Version adapters:**

Each schema version has an `N_to_Nplus1` and `Nplus1_to_N` function pair. The serializer walks the chain:

```python
SCHEMA_ADAPTERS = {
    0: SchemaAdapter(
        forward=adapt_v0_to_v1,
        backward=adapt_v1_to_v0,
    ),
    # Future versions register here
}

CURRENT_SCHEMA_VERSION = 1
```

**Design rule:** All adapters are **additive only**. A v1 payload will always contain all v0 fields plus new ones. Backward adapters strip new fields; forward adapters add defaults for missing fields. This eliminates ambiguity.

### 3.5 `diff.py` — State Differ, Merger, Patcher

**Responsibility:** Compare, merge, and patch working states. Enables branching agent sessions to reconcile their states.

**Types:**

- `StateDiff`: Describes what changed between `state_a` and `state_b`. Contains lists of added, removed, and modified items per model type.
- `PatchOperation`: A single atomic change (add_todo, complete_todo, set_context, etc.) that can be applied to a `WorkingState`.

**Operations:**

- `diff(state_a, state_b) → StateDiff` — Compute delta between two states
- `merge(state_a, state_b) → WorkingState` — Three-way merge: base + two branches → merged result
- `patch(state, diff) → WorkingState` — Apply a diff to a state, producing a new state

**Merge conflict resolution strategy (deterministic, no heuristics):**

1. **Todos:** By ID. If same ID has different status, COMPLETED wins (progress principle). If different content, `state_b` wins (recency principle).
2. **Context entries:** By key. `state_b`'s value always wins on conflict. Context is mutable by nature.
3. **Open loops:** By ID. Resolved beats unresolved. If both unresolved, `state_b`'s description wins.
4. **Intention:** `state_b`'s intention always wins. Last intention is the most recent.
5. **Metadata:** `updated_at` from `state_b` always wins on conflict.

### 3.6 `recovery.py` — Self-Healing Engine

**Responsibility:** Detect, validate, and recover from corrupted state data. Never throw an exception that the caller cannot handle — always produce *something* usable.

**Validation steps:**

1. **Schema check:** Payload has required top-level keys (`schema_version`, `id`, `created_at`)
2. **Type check:** Each field is of the expected type
3. **Referential integrity:** All `state_id` foreign keys in related tables point to a valid state
4. **Timestamp sanity:** `updated_at >= created_at`, `completed_at >= created_at` where applicable
5. **Uniqueness check:** No duplicate IDs within the same state

**Recovery strategy (graduated):**

| Corruption Level | Strategy |
|-----------------|----------|
| Missing optional field | Fill with default from schema definition |
| Unknown schema version | Attempt to adapt forward; if impossible, treat as raw data |
| Truncated JSON blob | Parse what exists, discard incomplete entries |
| Missing related rows | Reconstruct from `state_data` blob if available; otherwise empty |
| Unparseable file | Return empty `WorkingState` with error metadata; log warning |
| Completely missing state | Return `None`; caller handles "no prior state" |

**Migration strategy:**

```python
def migrate(payload: dict, target_version: int) -> dict:
    current = payload.get("schema_version", 0)
    while current < target_version:
        adapter = SCHEMA_ADAPTERS[current]
        payload = adapter.forward(payload)
        current += 1
    return payload
```

Migrations are always applied sequentially. No skipping versions.

### 3.7 `hooks.py` — Session Lifecycle

**Responsibility:** Provide a callback registry for session lifecycle events. Agents can hook into state transitions for custom behavior.

**Events:**

| Event | When Fired | Typical Use |
|-------|-----------|-------------|
| `on_save` | After a state is persisted | Audit logging, replication |
| `on_load` | After a state is loaded from storage | Cache warming, validation |
| `on_resume` | After a state is deserialized and validated | Context restoration, UI updates |
| `on_discard` | Before a state is discarded | Final logging, cleanup |
| `on_error` | When an error occurs in state operations | Alerting, fallback behavior |

**Hook contract:**

```python
def my_hook(event: str, state: WorkingState, **kwargs) -> None:
    """Hooks must not raise. Failures are logged and swallowed."""
    pass
```

**Registration:**

```python
hooks = SessionLifecycle()
hooks.register('on_save', my_hook)
hooks.unregister('on_save', my_hook)
```

Hooks are called in registration order. Execution is synchronous and blocking. A hook must complete before the next one runs.

### 3.8 `config.py` — Configuration

**Responsibility:** Single source of truth for all configurable behavior. Validated once at construction time.

```python
@dataclass(frozen=True)
class WyrdStateConfig:
    storage_path: Path = Path.home() / ".wyrdstate" / "states.db"
    backend: StorageBackend = StorageBackend.SQLITE
    max_history: int = 100        # max states to retain per session
    retention_days: int = 90      # auto-delete states older than this
    schema_version: int = 1       # current schema version
    auto_save: bool = False        # auto-save on state modification
    auto_save_interval: float = 30.0  # seconds between auto-saves
    compression: bool = False      # compress state_data blob with zlib
```

**Immutability:** `WyrdStateConfig` is frozen. To change configuration, create a new instance. This prevents runtime mutation of shared config.

---

## 4. Concurrency Model

**Design:** Thread-safe without global locks. Each `WorkingState` instance owns its storage connection via `threading.local`.

**Rules:**

1. A `WorkingState` instance is **not** thread-safe across threads. One thread per `WorkingState`.
2. Multiple `WorkingState` instances can read the same database concurrently (SQLite WAL mode).
3. Writes are serialized per-database via SQLite's built-in locking (WAL + IMMEDIATE transactions).
4. JSON backend uses `fcntl.flock` on POSIX and `msvcrt.locking` on Windows for inter-process safety.

**Calling convention:**

```python
# Thread 1 — Agent A
state_a = WorkingState(config=config)
state_a.resume()  # loads latest for Agent A's session
state_a.add_todo("Review PR")
state_a.save()

# Thread 2 — Agent B
state_b = WorkingState(config=config)
state_b.resume()  # loads latest for Agent B's session
state_b.set_intention("Deploy to production")
state_b.save()
```

**No shared state between threads.** The database is the coordination point, not memory.

---

## 5. Error Handling Strategy

All public methods use a consistent error model:

| Error | Raised When | Recovery |
|-------|------------|---------|
| `StateNotFoundError` | `load()` or `resume()` with nonexistent ID | Caller handles "no prior state" |
| `StateCorruptedError` | Validation fails and recovery cannot repair | `SelfHealer.recover()` returns best-effort state |
| `SchemaMismatchError` | Payload version exceeds current adapter chain | `SelfHealer.migrate()` attempts best-effort |
| `StorageWriteError` | Disk full, permissions, lock timeout | Retry with exponential backoff (3 attempts) |
| `ConcurrentWriteError` | Write conflict with another process | Retry after brief delay |

**No method ever raises a raw `Exception`.** All exceptions inherit from `WyrdStateError`.

**Hierarchy:**

```
WyrdStateError
├── StateNotFoundError
├── StateCorruptedError
├── SchemaMismatchError
├── StorageWriteError
└── ConcurrentWriteError
```

---

## 6. Retention & Cleanup

**Retention policy:** When the number of states for a session exceeds `max_history`, the oldest states are deleted in batches of 10. When states exceed `retention_days`, they are deleted on next `save()`.

**Cleanup triggers:**
- On `save()` — check if cleanup is needed
- On `resume()` — prune expired states before loading
- Explicitly via `WorkingState.cleanup()`

**Safety:** Cleanup is additive-destructive only in the storage layer. In-memory `WorkingState` objects are never affected by cleanup.

---

## 7. Dependency Graph

```
config.py          (no dependencies)
schema.py          (depends on: config.py for enums)
serializer.py      (depends on: schema.py, config.py)
storage.py         (depends on: schema.py, config.py, serializer.py)
diff.py            (depends on: schema.py)
recovery.py        (depends on: schema.py, serializer.py, storage.py, config.py)
hooks.py           (depends on: nothing — pure callback registry)
core.py            (depends on: schema.py, serializer.py, storage.py, diff.py, recovery.py, hooks.py, config.py)
```

The dependency graph is a DAG with no cycles. `core.py` is the single integration point.

---

## 8. File Structure

```
wyrdstate/
├── __init__.py        # Public API re-exports
├── core.py            # WorkingState class
├── schema.py          # Data models + enums
├── storage.py         # SQLiteStorage, JSONStorage, BackendRegistry
├── serializer.py      # Serialization + version adapters
├── diff.py            # StateDiffer, StateDiff, PatchOperation
├── recovery.py        # SelfHealer, ValidationResult
├── hooks.py           # SessionLifecycle, hook registration
├── config.py          # WyrdStateConfig dataclass
├── exceptions.py      # WyrdStateError hierarchy
└── _version.py        # __version__ = "0.1.0"

tests/
├── test_core.py
├── test_schema.py
├── test_storage.py
├── test_serializer.py
├── test_diff.py
├── test_recovery.py
├── test_hooks.py
├── test_config.py
└── conftest.py         # Shared fixtures

docs/
├── ARCHITECTURE.md
├── DOMAIN_MAP.md
└── INTERFACE.md
```

---

## 9. Design Decisions Log

| # | Decision | Rationale | Date |
|---|----------|-----------|------|
| D1 | UUID4 for all IDs | Prevents correlation, simplifies merge, no sequential dependency | 2026-05-08 |
| D2 | SQLite WAL mode | Enables concurrent reads during writes without blocking | 2026-05-08 |
| D3 | Frozen config dataclass | Prevents runtime mutation of shared configuration | 2026-05-08 |
| D4 | Additive-only schema migrations | Eliminates backward compatibility ambiguity | 2026-05-08 |
| D5 | One connection per WorkingState | Thread-safety without global locks | 2026-05-08 |
| D6 | Hooks are synchronous | Simplicity over performance; agents are not high-throughput | 2026-05-08 |
| D7 | JSON as fallback, not peer | SQLite is always preferred; JSON exists for constrained environments | 2026-05-08 |
| D8 | state_data blob in states table | Denormalized for read performance; related tables provide structured queries | 2026-05-08 |
| D9 | Deterministic merge strategy | No heuristics, no prompts, no LLM calls. Machine-deterministic always. | 2026-05-08 |

---

*This document is the authoritative architectural reference. Code that contradicts it is wrong. Code that cannot be traced to a decision here is suspicious.*