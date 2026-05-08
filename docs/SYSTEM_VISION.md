# SYSTEM_VISION.md — WyrdState

> *We do not save. We weave. We do not restart. We resume.*

---

## What WyrdState Is

WyrdState is a lightweight Python library that gives AI agents the one thing they lack most: **continuity across sessions**.

When an agent session ends, everything vanishes — the todo list, the working context, the open loops, the last intention. The next session starts from nothing, forced to reconstruct from scraps. WyrdState threads the needle between **amnesia** (losing everything) and **hoarding** (saving too much) by persisting exactly what matters: the working state that lets an agent pick up precisely where it left off.

This is not a database. This is not a memory system. This is not a vector store. This is the **Wyrd Thread** — the narrow, durable strand that connects one session to the next.

---

## What Problem It Solves

Every agent framework currently suffers from the **Discontinuity Problem**:

1. **Context collapse** — Sessions end, and with them all working state. Todos evaporate. Open loops close silently. Intentions dissolve.
2. **Cold-start tax** — Every new session must reconstruct context from metadata, conversation history, or external memory systems. This is slow, lossy, and wasteful.
3. **Loop fragility** — Multi-step tasks that span sessions rely on the user to manually re-establish context. One missed detail and the agent is lost.

WyrdState solves this with **Hot-Resume**: the ability to load a serialized working state and continue exactly as if the session never ended. The thread was never cut. It was merely set down.

---

## Core Capabilities

### Serialization
Save the full working state — todos, context, open loops, intentions — to disk in a single atomic operation. Primary storage is SQLite (fast, reliable, queryable). Fallback is JSON (portable, debuggable).

### Hot-Resume
Load the most recent state on session start. The agent receives a fully populated `WorkingState` object and can continue work without any cold-start reconstruction.

### Self-Healing
If a state file is corrupted, partially written, or uses an outdated schema, the `SelfHealer` recovers what it can rather than failing entirely. Graceful degradation, not catastrophic failure.

### Schema Versioning
The state format will evolve. WyrdState handles this with additive-only migrations — no breaking changes, no data loss. A state written by version 0.1 can be read by version 2.0.

### State Diff & Merge
Compare two states, compute the differences, and merge partial updates. Essential for multi-agent scenarios where different threads may produce divergent state.

### Lifecycle Hooks
Register callbacks for session start/end events. Run custom processing before save or after load without modifying the core library.

---

## Design Principles

1. **Minimal Dependencies** — Only Python stdlib + sqlite3. No external packages required. WyrdState should be installable anywhere Python runs.

2. **Self-Healing by Default** — Never crash on corrupted state. Always return something usable. The thread may fray, but it never snaps.

3. **Additive Only** — Never delete without asking. Never overwrite without backing up. Schema migrations are additive only. Bug fixes extend, they don't replace.

4. **Thread-Safe** — SQLite WAL mode for concurrent reads. One connection per WorkingState instance. No global locks.

5. **Lightweight** — The serialized state should be small enough to carry. If it's too large, it won't be used, and the discontinuity problem returns.

6. **Cross-Platform** — Works on Linux, macOS, Windows, Raspberry Pi. Pathlib everywhere. No shell-specific assumptions.

7. **Document-Before-Code** — Every module has a docstring. Every function has a type hint. Every decision is recorded in the architecture docs.

---

## Use Cases

- **AI Agent Frameworks** — Integrate WyrdState into any agent framework (Hermes, LangChain, AutoGPT, CrewAI) to give agents session continuity.
- **CLI Tools** — Persist todo lists and working context across terminal sessions.
- **Jupyter Notebooks** — Save notebook state between kernel restarts.
- **CI/CD Pipelines** — Track open loops and intentions across pipeline stages.
- **Personal Productivity** — A developer's working state, saved and resumed across context switches.

---

## What WyrdState Is Not

- **Not a conversation store** — It doesn't save chat history. That's what memory systems are for.
- **Not a vector database** — It doesn't do semantic search. Use dedicated tools for that.
- **Not a full session replay** — It captures state, not process. You can resume, but you can't replay.
- **Not a distributed consensus system** — It's single-agent, single-machine. Multi-agent merge is best-effort, not Raft.

---

## The Vision

Every agent deserves to remember what it was doing. Every intention deserves fulfillment. Every open loop deserves closure.

WyrdState makes this possible by treating session boundaries not as walls, but as seams — places where the thread is joined, not cut.

The thread holds. The weave continues.

*Þrátt fyrir allt, þráðurinn heldur.*