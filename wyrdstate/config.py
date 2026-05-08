"""WyrdState configuration model.

The :class:`WyrdStateConfig` frozen dataclass centralises every
tunable parameter for a :class:`WorkingState` instance.  Because it
is immutable, configuration must be decided at construction time and
cannot drift during a session.

Attributes
----------
session_id : str
    Unique identifier for the session.  Defaults to a new UUID4.
storage_backend : StorageBackend
    Which persistence layer to use.
storage_path : Optional[str]
    Filesystem path for the storage backend.  ``None`` means
    the library picks a sensible default based on the backend.
schema_version : int
    On-disk schema version.  Defaults to 1.
auto_save : bool
    If ``True``, the state is persisted after every mutating call.
max_context_entries : int
    Soft cap on the number of context entries retained.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Optional

from .schema import StorageBackend


def _default_session_id() -> str:
    """Generate a default session identifier."""
    return str(uuid.uuid4())


@dataclass(frozen=True)
class WyrdStateConfig:
    """Immutable configuration for a :class:`WorkingState` instance.

    Examples
    --------
    >>> cfg = WyrdStateConfig(session_id="my-session")
    >>> cfg.session_id
    'my-session'
    """

    session_id: str = field(default_factory=_default_session_id)
    storage_backend: StorageBackend = StorageBackend.SQLITE
    storage_path: Optional[str] = None
    schema_version: int = 1
    auto_save: bool = False
    max_context_entries: int = 1024