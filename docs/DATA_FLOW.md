# DATA_FLOW.md — WyrdState Agent State Serialization & Hot-Resume

> *"The map is not the territory, but without the map, the territory forgets you were ever there."*

---

## Overview

WyrdState captures the ephemeral working state of an AI agent — todos, context items, open loops, and intention variables — and persists it across sessions. When a new session begins, the agent resumes exactly where it left off, as if the gap never happened.

---

## Full Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        AGENT SESSION (LIVE)                        │
│                                                                     │
│  Agent mutates state:                                               │
│    ├── adds/completes Todos                                         │
│    ├── appends/evicts ContextItems                                  │
│    ├── creates/resolves OpenLoops                                   │
│    ├── reads/writes IntentVariables                                 │
│                                                                     │
│           │                                                         │
│           ▼                                                         │
│  ┌─────────────────┐                                               │
│  │  WorkingState    │  in-memory container for all four             │
│  │  (core.py)       │  dataclass collections                       │
│  └────┬─────┬──────┘                                               │
│       │     │                                                       │
│  save │     │ snapshot (manual checkpoint)                          │
│       │     │                                                       │
│ ──────╫─────╫────────────────────────────────────────────────────── │
│       │     │              SERIALIZATION BOUNDARY                   │
│ ──────╫─────╫────────────────────────────────────────────────────── │
│       │     │                                                       │
│       ▼     ▼                                                       │
│  ┌─────────────────┐                                               │
│  │  Serializer       │  to_dict() from_dict()                       │
│  │  (serializer.py)  │  version adapters for forward compat         │
│  └────┬──────────────┘                                              │
│       │                                                             │
│       │  dicts → JSON-serializable blobs                           │
│       │                                                             │
│       ▼                                                             │
│  ┌─────────────────────────────────┐                               │
│  │  Storage Backends                │                              │
│  │  (storage.py)                    │                              │
│  │  ┌──────────────┐ ┌──────────┐  │                              │
│  │  │ SQLiteStorage│ │JSONStorage│  │  primary / fallback          │
│  │  │  (default)   │ │          │  │                              │
│  │  └──────────────┘ └──────────┘  │                              │
│  └────────────┬────────────────────┘                              │
│               │                                                    │
└───────────────╫─────────────────────────────────────────────────────┘
                │
                │   PERSISTED STATE ON DISK
                │   (SQLite DB file or JSON directory)
                │
┌───────────────╫─────────────────────────────────────────────────────┐
│               ▼                 NEW SESSION                        │
│  ┌─────────────────────────────────┐                               │
│  │  Storage Backends                │                              │
│  │  load() → raw JSON blobs         │                             │
│  └────────────┬────────────────────┘                              │
│               │                                                    │
│               ▼                                                     │
│  ┌─────────────────┐                                               │
│  │  Serializer       │  from_dict() → dataclass instances         │
│  │  (serializer.py)  │  version adapt incoming if schema shifted   │
│  └────┬──────────────┘                                              │
│       │                                                             │
│       ▼                                                             │
│  ┌─────────────────┐    ┌──────────────┐                          │
│  │  SelfHealer      │───▶│ validation   │  recover/validate/migrate │
│  │  (recovery.py)   │    └──────────────┘                          │
│  └────┬──────────────┘                                              │
│       │  (validated dataclasses)                                   │
│       ▼                                                             │
│  ┌─────────────────┐                                               │
│  │  WorkingState    │  resume() reassembles in-memory state         │
│  │  (core.py)       │                                              │
│  └────┬─────────────┘                                              │
│       │                                                             │
│  ┌────┴──────────────────────────────────────────┐                │
│  │  Session Hooks (hooks.py)                      │                │
│  │  on_session_start(state)  → before agent runs   │                │
│  │  on_session_end(state)     → after agent stops   │                │
│  └─────────────────────────────────────────────────┘                │
│                                                                     │
│           │                                                         │
│           ▼                                                         │
│  ┌─────────────────────────────────────────┐                       │
│  │  Agent resumes work with full context    │                      │
│  │  - todos still tracked                  │                       │
│  │  - context items available              │                        │
│  │  - open loops still pending              │                       │
│  │  - intention variables intact            │                        │
│  └─────────────────────────────────────────┘                        │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Step-by-Step Flow

### 1. State Origin — Agent Mutations

```
Agent modifies WorkingState in memory:
  state.todos.append(Todo(text="Refactor parser", done=False))
  state.context.append(ContextItem(key="user_goal", value="Ship v0.1"))
  state.open_loops.append(OpenLoop(description="Awaiting API response", source="plugin"))
  state.intentions["retry_count"] = 3
```

No disk I/O happens yet. The `WorkingState` object is a live, mutable Python object
holding four collections of dataclass instances.

---

### 2. Serialization — Save Path

```
WorkingState.save()
      │
      ▼
  hooks.on_session_end(state)          ← pre-serialization hook
      │
      ▼
  Serializer.to_dict(state)
      │
      │  Each dataclass → OrderedDict with:
      │    - all fields as JSON-compatible values
      │    - "__version__" key for schema migration
      │    - "__type__" key for polymorphic reconstruction
      │
      ▼
  StorageBackend.persist(blob)
      │
      │  SQLiteStorage:  INSERT OR REPLACE into `state_snapshots` table
      │  JSONStorage:    Write to <session_id>.json file
      │
      ▼
  Disk (SQLite .db or .json directory)
```

**Key invariant:** `to_dict()` must produce a round-trippable blob —
`from_dict(to_dict(x)) == x` for every dataclass instance.

---

### 3. Storage — Persistence Layout

#### SQLite (primary backend)

```sql
CREATE TABLE state_snapshots (
    session_id   TEXT NOT NULL,
    created_at   TEXT NOT NULL,   -- ISO 8601 UTC
    version      INTEGER NOT NULL,  -- schema version
    blob         TEXT NOT NULL,     -- JSON blob
    PRIMARY KEY (session_id, created_at)
);
```

- Multiple snapshots per session (append-only by default).
- `resume()` loads the most recent snapshot for the given session.
- Manual `snapshot()` creates a named checkpoint within the same session.

#### JSON File (fallback backend)

```
<storage_dir>/
├── <session_id>/
│   ├── latest.json        ← always the current state
│   ├── snapshot_001.json  ← named snapshots
│   └── snapshot_002.json
```

- `latest.json` is atomically written (write to `.tmp`, then rename).
- Simple, human-readable, git-friendly.

---

### 4. Deserialization — Resume Path

```
WorkingState.resume(session_id)
      │
      ▼
  hooks.on_session_start(session_id)   ← pre-load hook
      │
      ▼
  StorageBackend.load(session_id)
      │
      │  SQLiteStorage:  SELECT blob FROM state_snapshots
      │                   WHERE session_id=? ORDER BY created_at DESC LIMIT 1
      │  JSONStorage:    Read <session_id>/latest.json
      │
      ▼
  Serializer.from_dict(raw_blob)
      │
      │  1. Read __version__ field
      │  2. Apply version adapters if schema has evolved
      │  3. Reconstruct dataclass instances from dict
      │
      ▼
  SelfHealer.validate(state)
      │
      │  - Check required fields present
      │  - Check field types match schema
      │  - Auto-recover: fill defaults for missing optional fields
      │  - Log warnings for any unrepairable fields
      │
      ▼
  WorkingState object (in-memory, ready for agent use)
```

---

### 5. Diff & Merge — Fork/Rejoin Flow

```
  Session A state          Session B state
       │                        │
       ▼                        ▼
  StateDiffer.diff(a, b)
       │
       │  Returns StateDiff:
       │    - todos_added, todos_removed, todos_changed
       │    - context_added, context_evicted
       │    - loops_opened, loops_closed
       │    - intentions_diverged
       │
       ▼
  StateDiffer.merge(base, a, b, strategy=Strategy.LAST_WRITE_WINS | Strategy.MANUAL)
       │
       │  Three-way merge against a common ancestor.
       │  Returns merged WorkingState.
       │
       ▼
  Merged state → persisted via normal save() path
```

Used when two agent forks diverged and need to reconcile.

---

### 6. Snapshot — Mid-Session Checkpoint

```
WorkingState.snapshot(name="before_refactor")
      │
      ▼
  Identical to save() path but:
    - Does NOT end the session
    - Stores alongside latest with a named tag
    - Useful for rollback points
```

---

## Data Model Shape

```
WorkingState
 │
 ├── session_id: str
 ├── created_at: str (ISO 8601)
 ├── version: int (schema version, currently 1)
 │
 ├── todos: list[Todo]
 │     ├── text: str
 │     ├── done: bool
 │     ├── priority: int (default 0)
 │     └── id: str (UUID)
 │
 ├── context: list[ContextItem]
 │     ├── key: str
 │     ├── value: Any (JSON-serializable)
 │     ├── ttl: int | None (eviction hint, None = forever)
 │     └── id: str (UUID)
 │
 ├── open_loops: list[OpenLoop]
 │     ├── description: str
 │     ├── source: str (module/plugin that created it)
 │     ├── created_at: str (ISO 8601)
 │     ├── resolved: bool
 │     └── id: str (UUID)
 │
 └── intentions: dict[str, IntentVariable]
       ├── key: str (the dict key)
       ├── value: Any (JSON-serializable)
       ├── mutable: bool (default True)
       └── id: str (UUID)
```

---

## Serialization Contract

```
┌──────────────┐         ┌──────────────┐         ┌──────────────┐
│  Dataclass    │─ to_dict→│  JSON Blob   │──persist─→│  Disk/DB     │
│  Instance    │         │  (OrderedDict)│         │              │
└──────────────┘         └──────────────┘         └──────────────┘
       ▲                                                   │
       │                                                   │
       │                                                   ▼
       │                                           ┌──────────────┐
       │                                           │  Disk/DB     │
       │         ┌──────────────┐         ┌────────│              │
       └─from_dict─│  JSON Blob   │◀──load───────┘              │
                 │  (parsed)    │         └──────────────┘
                 └──────────────┘
                      ▲
                      │
                 ┌────┴─────┐
                 │ Version   │
                 │ Adapters  │  ← applied during from_dict if
                 │ (per ver) │     blob.__version__ < CURRENT
                 └──────────┘
```

Each `from_dict` call:
1. Reads `__version__` from blob.
2. If version < CURRENT, applies sequential adapters (v1→v2, v2→v3, …).
3. If version > CURRENT, logs warning (forward-incompatibility).
4. Constructs dataclass instances from adapted dict.

---

## Hook Points

```
                    ┌────────────────────────────────────────┐
  SAVE FLOW:        │                                        │
                    │  agent calls save()                    │
                    │       │                                │
                    │       ▼                                │
                    │  on_session_end(state)  ←─ hooks.py   │
                    │       │                                │
                    │       ▼                                │
                    │  serializer.to_dict(state)             │
                    │       │                                │
                    │       ▼                                │
                    │  storage.persist(blob)                 │
                    └────────────────────────────────────────┘

                    ┌────────────────────────────────────────┐
  RESUME FLOW:      │                                        │
                    │  agent calls resume(session_id)        │
                    │       │                                │
                    │       ▼                                │
                    │  storage.load(session_id)              │
                    │       │                                │
                    │       ▼                                │
                    │  serializer.from_dict(blob)            │
                    │       │                                │
                    │       ▼                                │
                    │  selfhealer.validate(state)            │
                    │       │                                │
                    │       ▼                                │
                    │  on_session_start(state) ←─ hooks.py   │
                    │       │                                │
                    │       ▼                                │
                    │  return state to agent                 │
                    └────────────────────────────────────────┘
```

Hooks receive the full `WorkingState` object and may:
- Mutate it (e.g., clean up expired context items).
- Raise to abort the operation.
- Log, emit metrics, notify external services.

---

## Error Recovery Flow

```
StorageBackend.load(session_id)
      │
      │  ┌── Data found ──▶ normal resume path
      │  │
      │  ├── No data found ──▶ return None (fresh session)
      │  │
      │  └── Data corrupted / parse error
      │        │
      │        ▼
      │   SelfHealer.recover(raw_blob)
      │        │
      │        ├── Partial recovery possible
      │        │     │
      │        │     ▼
      │        │  Reconstruct what we can, log warnings
      │        │  Return partially-valid WorkingState
      │        │
      │        └── Total loss
      │              │
      │              ▼
      │           Return None, log error
      │              Agent starts fresh
      │
      ▼
  WorkingState or None
```

---

## Configuration Flow

```
WyrdStateConfig
 │
 ├── storage_backend: str = "sqlite"
 ├── storage_path: str = ".wyrdstate"       ← relative, never absolute
 ├── schema_version: int = 1
 ├── auto_snapshot: bool = False
 ├── snapshot_interval: int = 300            ← seconds, 0 = disabled
 ├── recovery_mode: str = "lenient"          ← "lenient" | "strict"
 └── hooks: list[callable] = []
      │
      ▼
  WyrdState(config)  ← injected at init time, never hardcoded
```

All paths are resolved relative to the working directory. No absolute paths ever appear in configuration defaults.

---

*Documented by Védis Eikleið, The Cartographer · Mythic Engineering*