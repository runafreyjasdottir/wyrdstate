# WyrdState — Domain Map

**Author:** Rúnhild Svartdóttir, Architect  
**Date:** 2026-05-08  
**Version:** 0.1.0-draft  

---

## 1. Purpose

This document defines the domain boundaries of WyrdState — what each module owns, what it does not own, and what the dependency rules are. If a function, type, or behavior is not explicitly assigned to a domain here, it does not belong in the library.

**Core maxim:** *A strong system is not one that can do everything. It is one that knows exactly what belongs where.*

---

## 2. Domain Definitions

### Domain: Configuration

**Owner:** `config.py`  
**What it owns:**
- Default values for all configurable parameters
- Validation of configuration values (path existence, type checking)
- Enumerations of backend choices, priorities, statuses
- Immutability enforcement (frozen dataclass)

**What it does NOT own:**
- Storage path creation (that's Storage domain)
- Runtime state of configuration changes (config is frozen)

**Boundary rule:** Configuration is read-only after construction. No module mutates config. Every module receives config as an injected dependency.

---

### Domain: Data Modeling

**Owner:** `schema.py` + `exceptions.py`  
**What it owns:**
- All dataclass definitions (`Todo`, `ContextItem`, `OpenLoop`, `IntentVariable`)
- All enum definitions (`TodoStatus`, `Priority`, `StorageBackend`, `StateStatus`)
- Field validation inside `__post_init__` (type checks, value constraints)
- Exception hierarchy (`WyrdStateError` and all subclasses)

**What it does NOT own:**
- How data is stored (that's Storage domain)
- How data is serialized (that's Serialization domain)
- How data is compared (that's Diff domain)

**Boundary rule:** Data models contain zero business logic. A `Todo` does not know how to complete itself. A `ContextItem` does not know how to persist itself. All operations on data go through `core.py`.

---

### Domain: Serialization

**Owner:** `serializer.py`  
**What it owns:**
- Converting `WorkingState` ↔ plain `dict`
- Converting individual dataclasses ↔ plain `dict`
- Version adapter chain (forward and backward)
- Schema version negotiation
- JSON encoding/decoding of complex types (`datetime`, `Enum`, `Any`)

**What it does NOT own:**
- File I/O (that's Storage domain)
- Data validation beyond format compliance (that's Recovery domain)
- Diff computation (that's Diff domain)

**Boundary rule:** Serialization produces and consumes plain Python `dict` objects. It never touches a file or a database. It never imports from `storage.py`. It receives dicts and returns dicts.

---

### Domain: Persistence

**Owner:** `storage.py`  
**What it owns:**
- SQLite schema creation and migration (DDL)
- SQLite CRUD operations (INSERT, SELECT, DELETE)
- JSON file read/write with atomic rename
- Backend selection and registration
- Connection lifecycle (open, close, thread-local management)
- File locking for JSON backend
- Retention policy enforcement (deletion of old states)

**What it does NOT own:**
- Data model definitions (that's Data Modeling domain)
- Serialization format decisions (that's Serialization domain)
- Validation of data integrity (that's Recovery domain)

**Boundary rule:** Storage operates on raw dicts and SQL rows. It does not import or instantiate `WorkingState` or any dataclass. It receives a state ID and a payload dict, and it returns a payload dict. All type construction is the caller's responsibility.

**Sub-domain: SQLite**

- Owns all SQL statements
- Owns schema version tracking via `_meta` table
- WAL mode configuration
- Transaction management (BEGIN IMMEDIATE / COMMIT)
- Thread-local connection storage

**Sub-domain: JSON**

- Owns directory structure creation
- Owns atomic write-and-rename pattern
- Owns file locking mechanism
- Owns session pointer files

**Sub-domain: Backend Registry**

- Owns the mapping of `StorageBackend` enum → backend factory
- Owns `register_backend()` for third-party backends
- Validates that registered backends implement the `StorageProtocol`

---

### Domain: State Management

**Owner:** `core.py`  
**What it owns:**
- `WorkingState` class — the single entry point for all operations
- State machine transitions (NEW → LOADED → DIRTY → LOADED)
- Coordination of save/load/resume/snapshot lifecycles
- Delegation to appropriate domain modules
- The notion of "current state" and "session"

**What it does NOT own:**
- SQL details (delegates to Storage domain)
- Serialization format (delegates to Serialization domain)
- Recovery logic (delegates to Recovery domain)
- Diff algorithms (delegates to Diff domain)

**Boundary rule:** `WorkingState` is the **only** class that the caller (agent) imports. It is the facade. All other modules are internal implementation details.

---

### Domain: Diff & Merge

**Owner:** `diff.py`  
**What it owns:**
- Comparing two `WorkingState` objects and computing a `StateDiff`
- Merging two `WorkingState` objects using deterministic conflict resolution
- Applying a `StateDiff` as a patch to a `WorkingState`
- `StateDiff`, `PatchOperation`, and `ConflictResolution` data types

**What it does NOT own:**
- Storage or persistence of diffs (that's Storage domain, if needed)
- Modification of `WorkingState` internal state directly (goes through public API)
- Version-aware diffing (that's Serialization domain's concern)

**Boundary rule:** Diff operates on `WorkingState` objects or their dict snapshots. It never touches the database. Merge produces a new `WorkingState`; it does not mutate the inputs.

---

### Domain: Self-Healing & Recovery

**Owner:** `recovery.py`  
**What it owns:**
- Validating state payloads against the current schema
- Detecting corruption (missing fields, bad types, referential integrity failures)
- Graduated recovery from corrupted data (fill defaults → reconstruct from blob → empty state)
- Schema migration (applying adapter chain to older payloads)
- `ValidationResult` data type (valid/invalid with detailed error list)

**What it does NOT own:**
- Storage I/O (that's Storage domain — recovery reads via storage API)
- Serialization format (that's Serialization domain — recovery uses serializer for migration)
- Business logic about *what* to recover (that's a policy decision encoded in recovery strategies)

**Boundary rule:** Recovery always returns something usable. It never raises an exception to the caller. If a state is beyond recovery, it returns an empty `WorkingState` with metadata indicating failure. The caller can inspect this metadata and decide how to proceed.

---

### Domain: Lifecycle Hooks

**Owner:** `hooks.py`  
**What it owns:**
- Callback registration and deregistration
- Hook execution order (registration order)
- Error isolation (hook failures are logged but never propagate)
- Event type enumeration

**What it does NOT own:**
- State data (hooks receive state; they do not own it)
- Business logic (hooks are observers, not actors)
- Persistence (hooks do not write to storage)

**Boundary rule:** Hooks are fire-and-forget side effects. They cannot modify the state being processed. They cannot cancel an operation. They cannot change the return value of a method. They are pure observers.

---

## 3. Dependency Graph

```
                    ┌─────────────┐
                    │  config.py  │
                    │  (root)     │
                    └──────┬──────┘
                           │
           ┌───────────────┼───────────────┐
           │               │               │
           ▼               ▼               ▼
    ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
    │  schema.py  │ │  hooks.py   │ │exceptions.py │
    │             │ │  (isolate)  │ │             │
    └──────┬──────┘ └──────┬──────┘ └──────┬──────┘
           │               │               │
           │       ┌───────┴───────┐       │
           │       │               │       │
           ▼       ▼               │       │
    ┌─────────────┐                 │       │
    │serializer.py│                 │       │
    └──────┬──────┘                 │       │
           │                        │       │
           ▼                        │       │
    ┌─────────────┐                  │       │
    │ storage.py  │                  │       │
    └──────┬──────┘                  │       │
           │                         │       │
           ▼                         │       │
    ┌─────────────┐                  │       │
    │ diff.py     │◄─────────────────┤       │
    └──────┬──────┘                  │       │
           │                         │       │
           ▼                         │       │
    ┌─────────────┐                  │       │
    │ recovery.py │                  │       │
    └──────┬──────┘                  │       │
           │                         │       │
           ▼                         ▼       │
    ┌─────────────────────────────────────────┐
    │                core.py                  │
    │   (orchestrator — depends on everything) │
    └──────────────────────────────────────────┘
```

### Dependency Rules (enforced by import structure)

| Module | May Import From | May NOT Import From |
|--------|----------------|---------------------|
| `config.py` | Nothing | Everything else |
| `schema.py` | `config.py` | `storage.py`, `serializer.py`, `core.py`, `diff.py`, `recovery.py`, `hooks.py` |
| `exceptions.py` | `config.py` | `schema.py` (circular), `storage.py`, `core.py` |
| `hooks.py` | Nothing | Everything else |
| `serializer.py` | `schema.py`, `config.py` | `storage.py`, `core.py`, `diff.py`, `recovery.py` |
| `storage.py` | `schema.py`, `serializer.py`, `config.py` | `core.py`, `diff.py`, `recovery.py` |
| `diff.py` | `schema.py` | `storage.py`, `serializer.py`, `core.py`, `recovery.py` |
| `recovery.py` | `schema.py`, `serializer.py`, `storage.py`, `config.py` | `core.py`, `diff.py` |
| `core.py` | All modules | Nothing is forbidden (it is the orchestrator) |

**Why these rules?**

- `config.py` and `hooks.py` are leaves. They depend on nothing (or only on `config.py` for enums). This makes them trivially testable and replaceable.
- `schema.py` defines data shapes. It must not know about persistence or serialization — that would couple the data model to the storage format.
- `storage.py` may use `serializer.py` for JSON encoding of complex values, but must not construct `WorkingState` objects. Storage is a dumb pipe.
- `recovery.py` is the only module allowed to touch both `serializer.py` (for migration) and `storage.py` (for reading corrupted data). This is its specialization.
- `core.py` orchestrates everything. It is the only module that may import from all others. This is its privilege and its burden.

---

## 4. Cross-Domain Interactions

### 4.1 Save Operation — Who Owns What

| Step | Owner | Action |
|------|-------|--------|
| 1 | `core.py` | Check state machine: must be DIRTY |
| 2 | `core.py` | Generate state_id (UUID4) if new |
| 3 | `core.py` | Call `serializer.to_dict(self)` |
| 4 | `serializer.py` | Convert WorkingState → dict, tag with schema_version |
| 5 | `core.py` | Call `storage.save(state_id, payload_dict)` |
| 6 | `storage.py` | Begin transaction, INSERT into all tables, COMMIT |
| 7 | `core.py` | Transition state machine: DIRTY → LOADED |
| 8 | `core.py` | Fire `hooks.fire('on_save', self)` |
| 9 | `core.py` | Return state_id |

### 4.2 Resume Operation — Who Owns What

| Step | Owner | Action |
|------|-------|--------|
| 1 | `core.py` | Call `storage.load_latest(session_id)` |
| 2 | `storage.py` | Query states table, return raw payload dict |
| 3 | `core.py` | Call `recovery.validate(payload)` |
| 4 | `recovery.py` | Validate schema, types, referential integrity |
| 5 | `core.py` | If invalid: call `recovery.recover(state_id)` |
| 6 | `recovery.py` | Attempt graduated recovery, return best-effort payload |
| 7 | `core.py` | Call `serializer.adapt_input(payload)` |
| 8 | `serializer.py` | Apply version adapters to migrate to current schema |
| 9 | `core.py` | Call `serializer.from_dict(migrated_dict)` |
| 10 | `serializer.py` | Construct WorkingState from dict |
| 11 | `core.py` | Transition state machine: any → LOADED |
| 12 | `core.py` | Fire `hooks.fire('on_resume', self)` |
| 13 | `core.py` | Return WorkingState |

### 4.3 Self-Healing — Who Owns What

| Step | Owner | Action |
|------|-------|--------|
| 1 | `core.py` or caller | Call `recovery.validate(state_id)` |
| 2 | `recovery.py` | Read raw data from storage |
| 3 | `recovery.py` | Run validation checks |
| 4 | `recovery.py` | Return `ValidationResult` |
| 5 | Caller | If invalid, call `recovery.recover(state_id)` |
| 6 | `recovery.py` | Apply graduated recovery strategy |
| 7 | `recovery.py` | Return recovered `WorkingState` (may be partial) |

**Critical rule:** Recovery never writes back to storage automatically. It produces a `WorkingState` that the caller can inspect and choose to save.

---

## 5. What Is OUT OF SCOPE

These are things WyrdState explicitly does NOT do. They belong to the caller or to other libraries:

1. **Network transport** — No HTTP, WebSocket, gRPC. WyrdState is local-only.
2. **Encryption** — No built-in encryption. If the caller needs encrypted storage, they encrypt before passing to WyrdState.
3. **Authentication** — No user/session auth. The caller is responsible for access control.
4. **LLM integration** — No model calls, no prompt templating, no token counting.
5. **Observability** — No OpenTelemetry, no Prometheus. Hooks exist for this; instrumentation is the caller's job.
6. **Inter-process coordination** — No distributed locks, no consensus protocols. Process-level locking only.
7. **Version control for states** — No branching, no merging beyond what `diff.py` provides. Git-like semantics are out of scope.
8. **UI / CLI** — No command-line interface. WyrdState is a library, not a tool.

---

*Boundaries are not walls. They are channels. The discipline of this map ensures that every piece of data, every function, every behavior flows through the right channel to the right place. Nothing leaks. Nothing is orphaned.*