# GOALS.md — WyrdState

> *Potential means nothing until it survives contact with effort.* — Eldra Járnsdóttir, Forge Worker

---

## Project Goals

### G1: Zero-Friction Serialization
An agent's working state can be saved in a single function call with zero configuration. `WorkingState.save()` Just Works™. Default storage path, default schema, default retention. The 80% case requires zero setup.

**Acceptance:** Save and load a WorkingState in under 5 lines of code with no configuration.

### G2: Hot-Resume with Full Context
Resuming from a serialized state restores all four data types (todos, context, open loops, intentions) with zero data loss. The agent can continue exactly where it left off — no reconstruction, no guessing.

**Acceptance:** Given identical operations before save and after resume, the state is bit-for-bit identical (excluding timestamps).

### G3: Self-Healing on Corruption
If a state file is corrupted, truncated, or uses an outdated schema, `SelfHealer.recover()` returns the best possible WorkingState rather than raising an exception. Graceful degradation always.

**Acceptance:** Inject random byte corruption into a state file. Recovery succeeds (returns a valid WorkingState) for corruptions affecting less than 50% of the file. Recovery returns an empty-but-valid WorkingState for total corruption.

### G4: Schema Version Forward Compatibility
A state written by WyrdState v0.1.0 can be read by v2.0.0. Migrations are additive only — new fields have defaults, removed fields are preserved as "ghost" data.

**Acceptance:** Write a state with schema v1, migrate to v3. All original data is preserved. No data loss.

### G5: Minimal Dependency Footprint
Only Python stdlib + sqlite3 (stdlib). Zero external dependencies. Installable via `pip install wyrdstate` with no build step.

**Acceptance:** `pip install wyrdstate` works on Python 3.10+ with no compilation. No C extensions. No system-level dependencies.

### G6: Thread-Safe Concurrent Access
Multiple threads can read from the same storage simultaneously. Writes are serialized per WorkingState instance. No global locks.

**Acceptance:** 10 concurrent reader threads + 1 writer thread. No data corruption. No deadlocks. All reads return valid state.

### G7: Cross-Platform Portability
Works identically on Linux, macOS, Windows, and Raspberry Pi (ARM). All paths use pathlib. No shell-specific code. No platform assumptions.

**Acceptance:** Full test suite passes on all four platforms. State files are portable across platforms.

---

## Milestones

### M1: Core Foundation (v0.1.0)
- [ ] `schema.py` — All data models (Todo, ContextItem, OpenLoop, IntentVariable)
- [ ] `serializer.py` — to_dict / from_dict with version handling
- [ ] `storage.py` — SQLite backend + JSON fallback
- [ ] `core.py` — WorkingState class with save/load/resume
- [ ] `config.py` — WyrdStateConfig dataclass

### M2: Advanced Features (v0.2.0)
- [ ] `diff.py` — StateDiffer with diff/merge/patch
- [ ] `recovery.py` — SelfHealer with validate/recover/migrate
- [ ] `hooks.py` — Session lifecycle hooks

### M3: Robustness & Polish (v0.3.0)
- [ ] Full test suite (100% statement coverage on core modules)
- [ ] Edge case hardening (corrupted files, schema migrations, concurrent access)
- [ ] Performance benchmarks (save/load < 10ms for typical state)
- [ ] Thread-safety verification

### M4: Release (v1.0.0)
- [ ] PyPI package
- [ ] Comprehensive README
- [ ] API documentation
- [ ] Integration examples for agent frameworks
- [ ] CI/CD pipeline

---

## Non-Goals

These are explicitly out of scope:

1. **Conversation history storage** — Use memory systems for this
2. **Vector search / semantic retrieval** — Use specialized tools
3. **Distributed consensus** — Single-agent, single-machine only
4. **Encryption at rest** — Delegate to the storage layer
5. **UI / CLI** — Library only, no user interface
6. **Multi-agent orchestration** — Merge is best-effort, not Raft

---

## Success Metrics

| Metric | Target |
|--------|--------|
| Save latency (typical state) | < 10ms |
| Load latency (typical state) | < 10ms |
| Recovery success rate (≤50% corruption) | > 95% |
| Test coverage (core modules) | > 95% |
| External dependencies | 0 |
| Lines of code (core) | < 2000 |
| Python version | ≥ 3.10 |