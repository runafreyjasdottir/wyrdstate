"""WyrdState exception hierarchy.

All custom exceptions inherit from WyrdStateError so callers can catch
the entire family with a single except clause, or drill down to a
specific subclass for fine-grained handling.

Exception tree::

    WyrdStateError
    ├── StateNotFoundError
    ├── StateCorruptedError
    ├── SchemaMismatchError
    ├── StorageWriteError
    └── ConcurrentWriteError
"""

from __future__ import annotations


class WyrdStateError(Exception):
    """Base exception for every error raised by the wyrdstate package."""

    def __init__(self, message: str = "", *args: object) -> None:
        self.message = message
        super().__init__(message, *args)

    def __str__(self) -> str:
        return self.message or super().__str__()


class StateNotFoundError(WyrdStateError):
    """Raised when attempting to load a state that does not exist in storage."""

    def __init__(self, session_id: str = "", message: str = "") -> None:
        self.session_id = session_id
        msg = message or f"State not found for session: {session_id!r}"
        super().__init__(msg)


class StateCorruptedError(WyrdStateError):
    """Raised when stored state data fails integrity checks."""

    def __init__(self, path: str = "", message: str = "") -> None:
        self.path = path
        msg = message or f"State data is corrupted at: {path!r}"
        super().__init__(msg)


class SchemaMismatchError(WyrdStateError):
    """Raised when a stored schema version is incompatible with the current version."""

    def __init__(
        self,
        stored_version: int = 0,
        expected_version: int = 0,
        message: str = "",
    ) -> None:
        self.stored_version = stored_version
        self.expected_version = expected_version
        msg = message or (
            f"Schema version mismatch: stored={stored_version}, "
            f"expected={expected_version}"
        )
        super().__init__(msg)


class StorageWriteError(WyrdStateError):
    """Raised when a storage backend fails to persist state data."""

    def __init__(self, path: str = "", message: str = "") -> None:
        self.path = path
        msg = message or f"Failed to write state to storage at: {path!r}"
        super().__init__(msg)


class ConcurrentWriteError(WyrdStateError):
    """Raised when a concurrent modification is detected during a write operation."""

    def __init__(self, session_id: str = "", message: str = "") -> None:
        self.session_id = session_id
        msg = message or f"Concurrent write detected for session: {session_id!r}"
        super().__init__(msg)