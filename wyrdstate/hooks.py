"""WyrdState session lifecycle hooks.

The :class:`SessionLifecycle` registry allows callers to attach
synchronous callbacks that fire when key state transitions happen
(e.g. ``on_session_start``, ``on_session_end``, ``on_save``,
``on_resume``).

Hooks are **observers**: they receive the state but cannot modify it
or cancel the operation.  For mutation, callers should wrap
:class:`WorkingState` methods directly.

Public API
----------
- :class:`SessionLifecycle` — registry and dispatcher.
"""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional

from .schema import StateStatus

logger = logging.getLogger(__name__)

# Type alias for hook callbacks.
HookCallback = Callable[[object], None]  # receives WorkingState


class SessionLifecycle:
    """Synchronous observer registry for :class:`WorkingState` events.

    Hooks are identified by event name strings.  The canonical events are:

    - ``on_session_start`` — fired after :meth:`WorkingState.resume`.
    - ``on_session_end`` — fired before :meth:`WorkingState.save`.
    - ``on_save`` — fired after a successful save.
    - ``on_resume`` — fired after a successful resume.
    - ``on_discard`` — fired after :meth:`WorkingState.discard`.

    Callbacks are called with the :class:`WorkingState` instance as
    their only argument.  They must not raise; any exception is logged
    and swallowed so that one faulty hook does not break others.

    Examples
    --------
    >>> lifecycle = SessionLifecycle()
    >>> lifecycle.register("on_save", lambda state: print(f"Saved {len(state.todos)} todos"))
    """

    def __init__(self) -> None:
        self._hooks: Dict[str, List[HookCallback]] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, event: str, callback: HookCallback) -> None:
        """Attach *callback* to *event*.

        Parameters
        ----------
        event : str
            Event name (e.g. ``"on_save"``).
        callback : callable
            A function that accepts a :class:`WorkingState`.

        Raises
        ------
        TypeError
            If *callback* is not callable.
        """
        if not callable(callback):
            raise TypeError(f"Hook callback must be callable, got {type(callback)!r}")
        if event not in self._hooks:
            self._hooks[event] = []
        if callback not in self._hooks[event]:
            self._hooks[event].append(callback)
            logger.debug("Registered hook %r for event %r", callback, event)

    def unregister(self, event: str, callback: HookCallback) -> None:
        """Remove *callback* from *event*.

        If the callback is not registered, this is a no-op.
        """
        if event in self._hooks:
            try:
                self._hooks[event].remove(callback)
                logger.debug("Unregistered hook %r from event %r", callback, event)
            except ValueError:
                pass

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    def fire(self, event: str, state: object) -> None:
        """Invoke all callbacks registered for *event*.

        Callbacks are called in registration order.  Exceptions are
        logged and swallowed so that a faulty hook does not prevent
        others from running.

        Parameters
        ----------
        event : str
            Event name.
        state : WorkingState
            The state instance to pass to each callback.
        """
        callbacks = self._hooks.get(event, [])
        logger.debug("Firing %d hooks for event %r", len(callbacks), event)
        for callback in callbacks:
            try:
                callback(state)
            except Exception:
                logger.exception(
                    "Hook %r for event %r raised an exception; continuing",
                    callback,
                    event,
                )

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def hooks_for(self, event: str) -> List[HookCallback]:
        """Return a copy of the callbacks registered for *event*."""
        return list(self._hooks.get(event, []))

    def events(self) -> List[str]:
        """Return a sorted list of events that have at least one hook."""
        return sorted(self._hooks.keys())

    def __repr__(self) -> str:
        return f"SessionLifecycle(events={self.events()})"