"""WyrdState core — the :class:`WorkingState` orchestrator.

This module owns the primary public API.  All mutations to the agent's
working state flow through :class:`WorkingState`, which enforces the
state machine::

    NEW  ──save()──►   LOADED
    LOADED ──modify──► DIRTY
    DIRTY   ──save()──► LOADED
    Any     ──discard()──► NEW

Public API
----------
- :class:`WorkingState` — the single entry point for state management.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import WyrdStateConfig
from .exceptions import (
    StateNotFoundError,
    StorageWriteError,
    WyrdStateError,
)
from .hooks import SessionLifecycle
from .schema import (
    ContextItem,
    IntentVariable,
    OpenLoop,
    Priority,
    StateStatus,
    StorageBackend,
    Todo,
    TodoStatus,
)
from .serializer import to_dict, from_dict
from .storage import JSONStorage, SQLiteStorage

logger = logging.getLogger(__name__)


class WorkingState:
    """The orchestrator for agent working state.

    A :class:`WorkingState` holds four collections:

    - **todos** — tracked tasks with status and priority.
    - **context** — key/value entries in the agent's context window.
    - **open_loops** — unresolved intentions or questions.
    - **intentions** — the agent's last stated goal.

    Parameters
    ----------
    config : WyrdStateConfig, optional
        Immutable configuration.  Defaults are sensible for most uses.

    Examples
    --------
    >>> state = WorkingState()
    >>> state.add_todo("Assemble the gas mower")
    >>> state.set_context("current_task", "lawn care")
    >>> state.add_open_loop("Need to call dad about mower setup")
    >>> state.set_intention("Mow the remaining lawn today")
    >>> state_id = state.save()
    >>> # ... later, in a new session ...
    >>> resumed = WorkingState.resume(state_id)
    >>> resumed.get_intention()
    'Mow the remaining lawn today'
    """

    def __init__(self, config: Optional[WyrdStateConfig] = None) -> None:
        self._config = config or WyrdStateConfig()
        self._todos: List[Todo] = []
        self._context: List[ContextItem] = []
        self._open_loops: List[OpenLoop] = []
        self._intentions: List[IntentVariable] = []
        self._status: StateStatus = StateStatus.NEW
        self._hooks: SessionLifecycle = SessionLifecycle()

        # Storage backend
        if self._config.storage_backend == StorageBackend.JSON:
            self._storage = JSONStorage(
                path=self._config.storage_path
                and __import__("pathlib").Path(self._config.storage_path)
                or None
            )
        else:
            self._storage = SQLiteStorage(
                path=self._config.storage_path
                and __import__("pathlib").Path(self._config.storage_path)
                or None
            )

    # ------------------------------------------------------------------
    # Properties (read-only)
    # ------------------------------------------------------------------

    @property
    def config(self) -> WyrdStateConfig:
        """Return the immutable configuration."""
        return self._config

    @property
    def status(self) -> StateStatus:
        """Return the current state-machine status."""
        return self._status

    @property
    def todos(self) -> List[Todo]:
        """Return a copy of the todo list."""
        return list(self._todos)

    @property
    def context(self) -> List[ContextItem]:
        """Return a copy of the context entries."""
        return list(self._context)

    @property
    def open_loops(self) -> List[OpenLoop]:
        """Return a copy of the open loops."""
        return list(self._open_loops)

    @property
    def intentions(self) -> List[IntentVariable]:
        """Return a copy of the intentions history."""
        return list(self._intentions)

    # ------------------------------------------------------------------
    # Todo operations
    # ------------------------------------------------------------------

    def add_todo(
        self,
        content: str,
        priority: Priority = Priority.MEDIUM,
        status: TodoStatus = TodoStatus.PENDING,
    ) -> Todo:
        """Add a new todo item.

        Parameters
        ----------
        content : str
            Human-readable task description.
        priority : Priority
            Urgency level (default MEDIUM).
        status : TodoStatus
            Initial status (default PENDING).

        Returns
        -------
        Todo
            The newly created todo.

        Raises
        ------
        ValueError
            If *content* is empty after stripping.
        """
        if not content.strip():
            raise ValueError("Todo content must not be empty")
        todo = Todo(content=content.strip(), priority=priority, status=status)
        self._todos.append(todo)
        self._status = StateStatus.DIRTY
        logger.debug("Added todo: %s", todo.id)
        self._auto_save()
        return todo

    def complete_todo(self, todo_id: str) -> Optional[Todo]:
        """Mark a todo as completed.

        Parameters
        ----------
        todo_id : str
            The ID of the todo to complete.

        Returns
        -------
        Todo or None
            The completed todo, or ``None`` if not found.
        """
        for i, todo in enumerate(self._todos):
            if todo.id == todo_id:
                now = datetime.now(timezone.utc).isoformat()
                completed = Todo(
                    id=todo.id,
                    content=todo.content,
                    status=TodoStatus.COMPLETED,
                    priority=todo.priority,
                    created_at=todo.created_at,
                    completed_at=now,
                )
                self._todos[i] = completed
                self._status = StateStatus.DIRTY
                logger.debug("Completed todo: %s", todo_id)
                self._auto_save()
                return completed
        logger.warning("Todo %s not found", todo_id)
        return None

    def cancel_todo(self, todo_id: str) -> Optional[Todo]:
        """Mark a todo as cancelled.

        Parameters
        ----------
        todo_id : str
            The ID of the todo to cancel.

        Returns
        -------
        Todo or None
            The cancelled todo, or ``None`` if not found.
        """
        for i, todo in enumerate(self._todos):
            if todo.id == todo_id:
                now = datetime.now(timezone.utc).isoformat()
                cancelled = Todo(
                    id=todo.id,
                    content=todo.content,
                    status=TodoStatus.CANCELLED,
                    priority=todo.priority,
                    created_at=todo.created_at,
                    completed_at=now,
                )
                self._todos[i] = cancelled
                self._status = StateStatus.DIRTY
                logger.debug("Cancelled todo: %s", todo_id)
                self._auto_save()
                return cancelled
        logger.warning("Todo %s not found", todo_id)
        return None

    # ------------------------------------------------------------------
    # Context operations
    # ------------------------------------------------------------------

    def set_context(self, key: str, value: Any, metadata: Optional[Dict[str, Any]] = None) -> ContextItem:
        """Set a context entry.  Overwrites any existing entry with the same key.

        Parameters
        ----------
        key : str
            Semantic key (e.g. ``"user_goal"``).
        value : Any
            JSON-serializable value.
        metadata : dict, optional
            Arbitrary metadata.

        Returns
        -------
        ContextItem
            The newly created context entry.
        """
        if not key.strip():
            raise ValueError("Context key must not be empty")
        # Remove existing entry with same key
        self._context = [c for c in self._context if c.key != key.strip()]
        item = ContextItem(
            key=key.strip(),
            value=value,
            metadata=metadata or {},
        )
        self._context.append(item)
        self._status = StateStatus.DIRTY
        logger.debug("Set context: %s", key)
        self._auto_save()
        return item

    def get_context(self, key: str) -> Optional[Any]:
        """Get the value of a context entry by key.

        Parameters
        ----------
        key : str
            The context key to look up.

        Returns
        -------
        Any or None
            The value, or ``None`` if the key is not found.
        """
        for item in self._context:
            if item.key == key:
                return item.value
        return None

    def remove_context(self, key: str) -> bool:
        """Remove a context entry by key.

        Returns
        -------
        bool
            ``True`` if an entry was removed, ``False`` otherwise.
        """
        before = len(self._context)
        self._context = [c for c in self._context if c.key != key]
        if len(self._context) < before:
            self._status = StateStatus.DIRTY
            logger.debug("Removed context: %s", key)
            self._auto_save()
            return True
        return False

    # ------------------------------------------------------------------
    # Open loop operations
    # ------------------------------------------------------------------

    def add_open_loop(self, description: str, context: str = "") -> OpenLoop:
        """Add a new open loop (unresolved intention or question).

        Parameters
        ----------
        description : str
            What is left open / unresolved.
        context : str, optional
            Additional context for resumption.

        Returns
        -------
        OpenLoop
            The newly created open loop.

        Raises
        ------
        ValueError
            If *description* is empty after stripping.
        """
        if not description.strip():
            raise ValueError("Open loop description must not be empty")
        loop = OpenLoop(description=description.strip(), context=context)
        self._open_loops.append(loop)
        self._status = StateStatus.DIRTY
        logger.debug("Added open loop: %s", loop.id)
        self._auto_save()
        return loop

    def resolve_open_loop(self, loop_id: str) -> Optional[OpenLoop]:
        """Mark an open loop as resolved.

        Parameters
        ----------
        loop_id : str
            The ID of the loop to resolve.

        Returns
        -------
        OpenLoop or None
            The resolved loop, or ``None`` if not found.
        """
        for i, loop in enumerate(self._open_loops):
            if loop.id == loop_id:
                now = datetime.now(timezone.utc).isoformat()
                resolved = OpenLoop(
                    id=loop.id,
                    description=loop.description,
                    context=loop.context,
                    created_at=loop.created_at,
                    resolved_at=now,
                )
                self._open_loops[i] = resolved
                self._status = StateStatus.DIRTY
                logger.debug("Resolved open loop: %s", loop_id)
                self._auto_save()
                return resolved
        logger.warning("Open loop %s not found", loop_id)
        return None

    # ------------------------------------------------------------------
    # Intention operations
    # ------------------------------------------------------------------

    def set_intention(self, intention: str) -> IntentVariable:
        """Set the current intention (the agent's last stated goal).

        This appends to the intentions history.  The most recent entry
        is the active intention.

        Parameters
        ----------
        intention : str
            The declared intention text.

        Returns
        -------
        IntentVariable
            The newly created intention.

        Raises
        ------
        ValueError
            If *intention* is empty after stripping.
        """
        if not intention.strip():
            raise ValueError("Intention must not be empty")
        intent = IntentVariable(intention=intention.strip())
        self._intentions.append(intent)
        self._status = StateStatus.DIRTY
        logger.debug("Set intention: %s", intention[:50])
        self._auto_save()
        return intent

    def get_intention(self) -> Optional[str]:
        """Return the most recent intention text, or ``None`` if empty."""
        if self._intentions:
            return self._intentions[-1].intention
        return None

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, session_id: Optional[str] = None) -> str:
        """Persist the current working state to storage.

        Parameters
        ----------
        session_id : str, optional
            Override the session ID for this save.  If ``None``, the
            config's session ID is used.

        Returns
        -------
        str
            The state ID (UUID4) assigned to this saved state.
        """
        if session_id is not None:
            from dataclasses import replace
            self._config = replace(self._config, session_id=session_id)

        state_id = str(uuid.uuid4())
        payload = to_dict(self)
        payload["id"] = state_id
        from datetime import datetime, timezone
        payload["created_at"] = payload.get("created_at", datetime.now(timezone.utc).isoformat())
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()

        self._hooks.fire("on_save", self)

        try:
            self._storage.save(state_id, payload)
        except Exception as exc:
            raise StorageWriteError(str(self._storage._path if hasattr(self._storage, '_path') else ""), str(exc)) from exc

        self._status = StateStatus.LOADED
        logger.info("Saved state %s", state_id)
        return state_id

    @classmethod
    def load(cls, state_id: str, config: Optional[WyrdStateConfig] = None) -> "WorkingState":
        """Load a specific state by ID.

        Parameters
        ----------
        state_id : str
            The state ID returned by :meth:`save`.
        config : WyrdStateConfig, optional
            Configuration for the new state.  If ``None``, defaults are used.

        Returns
        -------
        WorkingState
            The loaded state.

        Raises
        ------
        StateNotFoundError
            If no state with the given ID exists.
        """
        instance = cls(config=config)
        payload = instance._storage.load(state_id)
        loaded = from_dict(payload)
        return loaded

    @classmethod
    def resume(cls, state_id: Optional[str] = None, config: Optional[WyrdStateConfig] = None) -> "WorkingState":
        """Resume from a previously saved state.

        If *state_id* is ``None``, the most recent state is loaded.

        Parameters
        ----------
        state_id : str, optional
            Specific state ID to resume.  If ``None``, loads latest.
        config : WyrdStateConfig, optional
            Configuration override.

        Returns
        -------
        WorkingState
            The resumed state.
        """
        from .recovery import SelfHealer

        instance = cls(config=config)
        try:
            if state_id is not None:
                payload = instance._storage.load(state_id)
            else:
                payload = instance._storage.load_latest()
        except StateNotFoundError:
            logger.info("No saved state found; returning empty state")
            return cls(config=config)

        # Validate and recover if needed
        result = SelfHealer.validate(payload)
        if not result.valid:
            logger.warning("State validation failed: %s; attempting recovery", result)
        loaded = SelfHealer.recover(payload, result)

        loaded._hooks.fire("on_resume", loaded)
        loaded._status = StateStatus.LOADED
        logger.info("Resumed state (valid=%s)", result.valid)
        return loaded

    def snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of the current state as a dict.

        This does **not** persist — it is an in-memory snapshot for
        inspection or passing to :class:`StateDiffer`.

        Returns
        -------
        dict
            A JSON-friendly snapshot of the current state.
        """
        return to_dict(self)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def discard(self) -> None:
        """Reset the working state to empty (status → NEW).

        This clears all todos, context, open loops, and intentions
        but does not delete the persisted state from storage.
        """
        self._todos = []
        self._context = []
        self._open_loops = []
        self._intentions = []
        self._status = StateStatus.NEW
        self._hooks.fire("on_discard", self)
        logger.info("Discarded working state")

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return (
            f"WorkingState(todos={len(self._todos)}, "
            f"ctx={len(self._context)}, "
            f"loops={len(self._open_loops)}, "
            f"intents={len(self._intentions)}, "
            f"status={self._status.value})"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _auto_save(self) -> None:
        """Save automatically if config.auto_save is True."""
        if self._config.auto_save and self._status == StateStatus.DIRTY:
            try:
                self.save()
            except Exception:
                logger.debug("Auto-save skipped (status=%s)", self._status.value)