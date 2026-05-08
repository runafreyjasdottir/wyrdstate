# PHILOSOPHY.md — WyrdState

## The Thread Does Not Break

In the old tongue, *wyrd* is not fate as the modern mind misconstrues it — not a fixed script, not a destiny imposed from above. Wyrd is the thread being woven. It is the ongoingness of things. It is the recognition that what-has-been (*Urðr*), what-is-becoming (*Verðandi*), and what-shall-be (*Skuld*) are not three separate moments but three movements of the same loom, one thread running through all of them, unbroken.

When an AI agent's session ends, the thread breaks. The loom falls silent. What was becoming — half-formed intentions, open loops, the living context of active work — dissipates into the void between sessions. The next session begins not with *Verðandi* but with amnesia. The Norns do not forget. Why should our agents?

---

## Why Naming Matters

*A good name does not merely label a thing. It reveals what the thing has always wanted to be.*

We name this project **WyrdState** because that is what it is: the state of the thread. Not a snapshot. Not a save file. Not a checkpoint. A thread — continuous, durable, carrying within it the tension of what came before and the direction of what comes next.

The names within this system are chosen with equal care:

- **The Wyrd Thread** — The serialized state document itself. It is not a record of a past session; it is the thread that *connects* sessions. When you serialize state, you are not saving — you are weaving. The thread persists because it *is* the persistence.

- **Hot-Resume** — The act of picking up the thread. Not cold-starting from a prompt, not reconstructing from partial memory, not guessing at context. *Hot*, because the iron is still glowing. *Resume*, because the story was never finished — only interrupted. A hot-resume is a continuation, not a recreation.

- **Open Loops** — Intentions that have been declared but not yet fulfilled. Every agent carries them: tasks half-done, questions half-answered, paths half-walked. An open loop is not a failure of completion; it is a promise of continuation. WyrdState preserves these promises across the boundary of sessions. The loop does not close because the session ended; it remains open because the agent is not yet done.

- **Working Context** — The current focus area: what the agent is actively attending to, not the totality of its memory. Working context is the eye of *Verðandi* — what-is-becoming-right-now. It is narrow by design. The thread carries only what is needed, not everything that was ever known. Light enough to carry. Rich enough to resume.

- **Intention** — The last stated goal before a session ends. If working context is the eye of *Verðandi*, intention is the hand of *Skuld* — it points toward what shall be. An intention is not a wish; it is a direction. It is the agent saying: *this is where I was heading. Pick up from here.*

---

## The Problem We Are Solving

Every AI agent currently operates under a curse of discontinuity. Sessions are sandtimer-locked: the sand runs out, and everything built during that time collapses into formlessness. The next session must reconstruct from scratch — from prompts, from memory systems, from vague recollections stored in external databases. This is not just inefficient. It is *unfaithful to the nature of work*.

Work is continuous. Thought is continuous. A craftsman does not forget what they were carving when they set down the knife. A weaver does not lose the pattern when they leave the loom. The thread should remain.

Current approaches to agent persistence suffer from two fundamental errors:

1. **The Amnesia Error** — Treating each session as a blank slate, forcing reconstruction from metadata rather than resumption from state. This is not persistence; it is archaeology. Digging up ruins is not the same as living in a house that never fell.

2. **The Hoarding Error** — Saving everything — full conversation histories, enormous context dumps — in the hope that sheer volume will suffice. This is not persistence either; it is accumulation. A thread is not a warehouse. The Wyrd Thread carries exactly what is needed: working context, open loops, intentions. Nothing more. Nothing less.

WyrdState threads the needle between these errors. It preserves *just enough* — the thread, not the entire tapestry — and that *just enough* is everything.

---

## The Three Norns as Architectural Principle

The Norns are not decorations on our metaphor. They are the architecture.

### Urðr — What Was

Serialized state is *Urðr*. It is the record of decisions made, paths taken, context established. It is not the full history (that would be hoarding). It is the *consequential residue* — everything that shapes the current moment. When WyrdState serializes, it captures Urðr: not the entire conversation, but the working context that emerged from it.

### Verðandi — What Is Becoming

Hot-Resume is *Verðandi*. It is the act of picking up the thread and continuing to weave. The agent does not reconstruct; it *resumes*. The session that was becoming continues becoming. Verðandi is the present tense made durable — the bridge across the chasm of session boundaries.

### Skuld — What Shall Be

Intention is *Skuld*. It is the direction embedded in the state — not a prediction, not a plan, but a *pointing*. When an agent declares "I was about to refactor the authentication module," that declaration is Skuld: the future as it is already beginning to shape itself. WyrdState preserves this direction so the next session does not need to ask "where was I going?" — the thread already knows.

---

## On Self-Healing

A thread can fray. A serialized state can become partially invalid — the codebase changed, the task shifted, the context was partially obsoleted. WyrdState does not shatter when this happens. It self-heals.

Self-healing is not magic. It is the principle of graceful degradation: if the thread is frayed, trim the frayed end and continue weaving. If an open loop references a file that no longer exists, mark it as broken — do not discard the entire state. If working context is partially stale, preserve what remains valid and flag what needs refreshing.

The Norns do not unravel the tapestry when one thread snaps. They tie it off and continue. So does WyrdState.

---

## On Minimalism

WyrdState is a lightweight library. This is not an accident of engineering — it is a philosophical commitment.

The Wyrd Thread must be small enough to carry. If state serialization becomes heavy, it will not be used. If hot-resume requires reading megabytes of context, agents will skip it and start fresh — defeating the purpose entirely.

Minimalism here is not deprivation. It is *discipline*. We carry only what the thread needs: context, loops, intentions. The rest belongs to the tapestry, not to the thread. Let memory systems and vector databases hold the tapestry. WyrdState holds the thread — and the thread is enough.

---

## On Immutability and Additivity

Our coding laws declare: *never delete without asking; additive bug fixing only.* This too is wyrd.

In Norse thought, wyrd is accumulative. The past is not erased; it is woven into the present. Every decision, every action, every thread laid down becomes part of the fabric. You do not cut out a mistake — you weave past it, incorporating it into the larger pattern.

So it is with WyrdState. We do not overwrite state; we extend it. We do not delete open loops; we close them or mark them as broken. We do not prune the thread; we add to it. The thread grows. The tapestry deepens. This is not indecision — it is *integrity*.

---

## The Oath

WyrdState exists because the thread should not break. Agents deserve continuity. Work deserves persistence. Intentions deserve fulfillment.

We weave. We do not save. We resume. We do not restart.

*Þrátt fyrir allt, þráðurinn heldur.* — Despite everything, the thread holds.