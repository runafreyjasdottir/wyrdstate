"""WyrdState self-healing, validation, and schema migration.

The :class:`SelfHealer` validates stored state, recovers from
corruption, and migrates schemas.  Its core principle: **always return
something usable**.  It never raises on corruption — it degrades
gracefully.

Public API
----------
- :class:`ValidationResult` — outcome of a validation check.
- :class:`SelfHealer` — validate, recover, and migrate states.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .serializer import to_dict, from_dict, migrate, CURRENT_SCHEMA_VERSION
from .exceptions import StateCorruptedError

if TYPE_CHECKING:
    from .core import WorkingState

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Outcome of a state validation check.

    Attributes
    ----------
    valid : bool
        Whether the state passed all checks.
    errors : list[str]
        Human-readable descriptions of each problem found.
    warnings : list[str]
        Non-fatal issues that were auto-corrected.
    """

    valid: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def add_error(self, message: str) -> None:
        """Record a validation error and mark the result as invalid."""
        self.errors.append(message)
        self.valid = False

    def add_warning(self, message: str) -> None:
        """Record a non-fatal warning."""
        self.warnings.append(message)

    def __str__(self) -> str:
        status = "VALID" if self.valid else "INVALID"
        parts = [status]
        if self.errors:
            parts.append(f"Errors: {len(self.errors)}")
        if self.warnings:
            parts.append(f"Warnings: {len(self.warnings)}")
        return " | ".join(parts)


class SelfHealer:
    """Validate, recover, and migrate :class:`WorkingState` data.

    The healer operates on raw dict payloads (as loaded from storage)
    rather than on :class:`WorkingState` instances, because corruption
    may prevent deserialization.
    """

    @staticmethod
    def validate(payload: Dict[str, Any]) -> ValidationResult:
        """Check a raw payload for structural problems.

        Parameters
        ----------
        payload : dict
            A deserialized state dict (as loaded from storage).

        Returns
        -------
        ValidationResult
            Structured report of problems found.
        """
        result = ValidationResult()

        # Top-level keys
        required_keys = {"schema_version", "todos", "context", "open_loops", "intentions"}
        for key in required_keys:
            if key not in payload:
                result.add_error(f"Missing required key: {key!r}")

        # Schema version check
        sv = payload.get("schema_version", 0)
        if not isinstance(sv, int) or sv < 1:
            result.add_error(f"Invalid schema_version: {sv!r} (expected int >= 1)")
        elif sv > CURRENT_SCHEMA_VERSION:
            result.add_warning(
                f"Schema version {sv} is newer than current {CURRENT_SCHEMA_VERSION}"
            )

        # Validate list fields
        for list_key in ("todos", "context", "open_loops", "intentions"):
            val = payload.get(list_key)
            if val is not None and not isinstance(val, list):
                result.add_error(f"Key {list_key!r} must be a list, got {type(val).__name__}")
            elif val is None:
                result.add_warning(f"Key {list_key!r} is missing; defaulting to empty list")

        # Validate todos
        if isinstance(payload.get("todos"), list):
            for i, todo in enumerate(payload["todos"]):
                if not isinstance(todo, dict):
                    result.add_error(f"Todo[{i}] is not a dict")
                    continue
                if not todo.get("content", "").strip():
                    result.add_error(f"Todo[{i}] has empty content")

        # Validate context items
        if isinstance(payload.get("context"), list):
            for i, ctx in enumerate(payload["context"]):
                if not isinstance(ctx, dict):
                    result.add_error(f"ContextItem[{i}] is not a dict")
                    continue
                if not ctx.get("key", "").strip():
                    result.add_error(f"ContextItem[{i}] has empty key")

        # Validate open loops
        if isinstance(payload.get("open_loops"), list):
            for i, loop in enumerate(payload["open_loops"]):
                if not isinstance(loop, dict):
                    result.add_error(f"OpenLoop[{i}] is not a dict")
                    continue
                if not loop.get("description", "").strip():
                    result.add_error(f"OpenLoop[{i}] has empty description")

        # Validate intentions
        if isinstance(payload.get("intentions"), list):
            for i, intent in enumerate(payload["intentions"]):
                if not isinstance(intent, dict):
                    result.add_error(f"IntentVariable[{i}] is not a dict")
                    continue
                if not intent.get("intention", "").strip():
                    result.add_error(f"IntentVariable[{i}] has empty intention")

        return result

    @staticmethod
    def recover(
        payload: Dict[str, Any],
        result: Optional[ValidationResult] = None,
    ) -> "WorkingState":
        """Recover a :class:`WorkingState` from a potentially corrupted payload.

        The healer always returns *something*.  If the payload is
        beyond recovery, it returns an empty but valid state.

        Parameters
        ----------
        payload : dict
            A deserialized state dict (possibly corrupted).
        result : ValidationResult, optional
            A prior validation result.  If not provided, validation
            is run automatically.

        Returns
        -------
        WorkingState
            A usable state object — possibly empty, never None.
        """
        if result is None:
            result = SelfHealer.validate(payload)

        # Apply schema migrations first
        try:
            payload = migrate(payload, CURRENT_SCHEMA_VERSION)
        except Exception as exc:
            logger.warning("Schema migration failed, using raw payload: %s", exc)

        # Ensure required keys exist with defaults
        payload.setdefault("schema_version", CURRENT_SCHEMA_VERSION)
        payload.setdefault("session_id", "")
        payload.setdefault("state_status", "new")
        payload.setdefault("todos", [])
        payload.setdefault("context", [])
        payload.setdefault("open_loops", [])
        payload.setdefault("intentions", [])
        config = payload.setdefault("config", {})
        config.setdefault("session_id", payload.get("session_id", ""))
        config.setdefault("storage_backend", "sqlite")
        config.setdefault("schema_version", payload.get("schema_version", 1))
        config.setdefault("auto_save", False)
        config.setdefault("max_context_entries", 1024)

        # Filter out invalid items
        if isinstance(payload.get("todos"), list):
            payload["todos"] = [
                t for t in payload["todos"]
                if isinstance(t, dict) and t.get("content", "").strip()
            ]

        if isinstance(payload.get("context"), list):
            payload["context"] = [
                c for c in payload["context"]
                if isinstance(c, dict) and c.get("key", "").strip()
            ]

        if isinstance(payload.get("open_loops"), list):
            payload["open_loops"] = [
                l for l in payload["open_loops"]
                if isinstance(l, dict) and l.get("description", "").strip()
            ]

        if isinstance(payload.get("intentions"), list):
            payload["intentions"] = [
                i for i in payload["intentions"]
                if isinstance(i, dict) and i.get("intention", "").strip()
            ]

        try:
            return from_dict(payload)
        except Exception as exc:
            logger.error("Full recovery failed, returning empty state: %s", exc)
            from .core import WorkingState
            return WorkingState()

    @staticmethod
    def migrate_payload(
        payload: Dict[str, Any],
        target_version: int = CURRENT_SCHEMA_VERSION,
    ) -> Dict[str, Any]:
        """Migrate a raw payload to the target schema version.

        This is a convenience wrapper around :func:`serializer.migrate`.

        Parameters
        ----------
        payload : dict
            A deserialized state dict.
        target_version : int
            The schema version to migrate towards.

        Returns
        -------
        dict
            The migrated payload.
        """
        return migrate(payload, target_version)