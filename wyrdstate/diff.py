"""WyrdState diff, merge, and patch operations.

The :class:`StateDiffer` compares two :class:`WorkingState` instances
and produces a :class:`StateDiff` that can be inspected, merged, or
applied as a patch.

Public API
----------
- :class:`StateDiff` — represents the differences between two states.
- :class:`StateDiffer` — compute diffs, merge states, apply patches.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set

from .schema import (
    ContextItem,
    IntentVariable,
    OpenLoop,
    Priority,
    Todo,
    TodoStatus,
)

if TYPE_CHECKING:
    from .core import WorkingState


@dataclass
class StateDiff:
    """Represents the differences between two WorkingState instances.

    Attributes
    ----------
    todos_added : list[Todo]
        Todos present in the new state but not the old.
    todos_removed : list[str]
        IDs of todos present in the old state but not the new.
    todos_changed : list[Todo]
        Todos whose content or status differs between states.
    context_added : list[ContextItem]
        Context items present in the new state but not the old.
    context_removed : list[str]
        Keys of context items present in the old state but not the new.
    context_changed : list[ContextItem]
        Context items whose values differ between states.
    loops_added : list[OpenLoop]
        Open loops present in the new state but not the old.
    loops_removed : list[str]
        IDs of open loops present in the old state but not the new.
    loops_resolved : list[str]
        IDs of open loops that were resolved in the new state.
    intentions_added : list[IntentVariable]
        Intentions present in the new state but not the old.
    """

    todos_added: List[Todo] = field(default_factory=list)
    todos_removed: List[str] = field(default_factory=list)
    todos_changed: List[Todo] = field(default_factory=list)
    context_added: List[ContextItem] = field(default_factory=list)
    context_removed: List[str] = field(default_factory=list)
    context_changed: List[ContextItem] = field(default_factory=list)
    loops_added: List[OpenLoop] = field(default_factory=list)
    loops_removed: List[str] = field(default_factory=list)
    loops_resolved: List[str] = field(default_factory=list)
    intentions_added: List[IntentVariable] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        """Return True if any differences exist."""
        return (
            bool(self.todos_added)
            or bool(self.todos_removed)
            or bool(self.todos_changed)
            or bool(self.context_added)
            or bool(self.context_removed)
            or bool(self.context_changed)
            or bool(self.loops_added)
            or bool(self.loops_removed)
            or bool(self.loops_resolved)
            or bool(self.intentions_added)
        )

    def summary(self) -> str:
        """Return a human-readable summary of the diff."""
        lines: List[str] = []
        if self.todos_added:
            lines.append(f"+{len(self.todos_added)} todos")
        if self.todos_removed:
            lines.append(f"-{len(self.todos_removed)} todos")
        if self.todos_changed:
            lines.append(f"~{len(self.todos_changed)} todos changed")
        if self.context_added:
            lines.append(f"+{len(self.context_added)} context items")
        if self.context_removed:
            lines.append(f"-{len(self.context_removed)} context items")
        if self.context_changed:
            lines.append(f"~{len(self.context_changed)} context items changed")
        if self.loops_added:
            lines.append(f"+{len(self.loops_added)} open loops")
        if self.loops_removed:
            lines.append(f"-{len(self.loops_removed)} open loops")
        if self.loops_resolved:
            lines.append(f"✓{len(self.loops_resolved)} loops resolved")
        if self.intentions_added:
            lines.append(f"+{len(self.intentions_added)} intentions")
        return ", ".join(lines) if lines else "no changes"


class StateDiffer:
    """Compute diffs, merge states, and apply patches.

    All methods are class methods so the differ can be used without
    instantiation, though ``StateDiffer()`` works too.
    """

    @staticmethod
    def diff(old_state: "WorkingState", new_state: "WorkingState") -> StateDiff:
        """Compare two :class:`WorkingState` instances.

        Parameters
        ----------
        old_state : WorkingState
            The earlier / baseline state.
        new_state : WorkingState
            The later / current state.

        Returns
        -------
        StateDiff
            A structured representation of all differences.
        """
        old_todos = {t.id: t for t in old_state.todos}
        new_todos = {t.id: t for t in new_state.todos}

        todos_added = [t for tid, t in new_todos.items() if tid not in old_todos]
        todos_removed = [tid for tid in old_todos if tid not in new_todos]
        todos_changed = [
            new_todos[tid]
            for tid in new_todos
            if tid in old_todos and new_todos[tid] != old_todos[tid]
        ]

        old_ctx = {c.key: c for c in old_state.context}
        new_ctx = {c.key: c for c in new_state.context}

        context_added = [c for k, c in new_ctx.items() if k not in old_ctx]
        context_removed = [k for k in old_ctx if k not in new_ctx]
        context_changed = [
            new_ctx[k] for k in new_ctx if k in old_ctx and new_ctx[k] != old_ctx[k]
        ]

        old_loops = {l.id: l for l in old_state.open_loops}
        new_loops = {l.id: l for l in new_state.open_loops}

        loops_added = [l for lid, l in new_loops.items() if lid not in old_loops]
        loops_removed = [lid for lid in old_loops if lid not in new_loops]
        loops_resolved = [
            lid
            for lid, l in new_loops.items()
            if lid in old_loops
            and old_loops[lid].resolved_at is None
            and l.resolved_at is not None
        ]

        old_intentions = {i.id: i for i in old_state.intentions}
        new_intentions = {i.id: i for i in new_state.intentions}
        intentions_added = [
            i for iid, i in new_intentions.items() if iid not in old_intentions
        ]

        return StateDiff(
            todos_added=todos_added,
            todos_removed=todos_removed,
            todos_changed=todos_changed,
            context_added=context_added,
            context_removed=context_removed,
            context_changed=context_changed,
            loops_added=loops_added,
            loops_removed=loops_removed,
            loops_resolved=loops_resolved,
            intentions_added=intentions_added,
        )

    @staticmethod
    def merge(
        base_state: "WorkingState",
        delta: StateDiff,
    ) -> "WorkingState":
        """Apply a :class:`StateDiff` to a :class:`WorkingState`.

        The merge strategy is additive:

        - Added items are appended.
        - Removed items are excluded.
        - Changed items use the **new** version.
        - Resolved loops are carried through.

        Parameters
        ----------
        base_state : WorkingState
            The baseline state to merge into.
        delta : StateDiff
            The diff to apply.

        Returns
        -------
        WorkingState
            A new state with the diff applied.
        """
        # Build new todo list
        new_todos = {t.id: t for t in base_state.todos}
        for tid in delta.todos_removed:
            new_todos.pop(tid, None)
        for t in delta.todos_added:
            new_todos[t.id] = t
        for t in delta.todos_changed:
            new_todos[t.id] = t

        # Build new context
        new_context = {c.key: c for c in base_state.context}
        for key in delta.context_removed:
            new_context.pop(key, None)
        for c in delta.context_added:
            new_context[c.key] = c
        for c in delta.context_changed:
            new_context[c.key] = c

        # Build new open loops
        new_loops = {l.id: l for l in base_state.open_loops}
        for lid in delta.loops_removed:
            new_loops.pop(lid, None)
        for l in delta.loops_added:
            new_loops[l.id] = l

        # Build new intentions (append)
        new_intentions = list(base_state.intentions) + list(delta.intentions_added)

        # Create new WorkingState from merged data
        from .core import WorkingState

        merged = WorkingState(config=base_state.config)
        merged._todos = list(new_todos.values())
        merged._context = list(new_context.values())
        merged._open_loops = list(new_loops.values())
        merged._intentions = new_intentions
        merged._status = base_state.status

        return merged

    @staticmethod
    def patch(
        target: "WorkingState",
        diff: StateDiff,
    ) -> "WorkingState":
        """Apply a diff to a target state (alias for :meth:`merge`)."""
        return StateDiffer.merge(target, diff)