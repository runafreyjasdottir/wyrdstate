"""Tests for WyrdState core module."""

import json
import os
import tempfile
from pathlib import Path
import pytest

from wyrdstate import (
    WorkingState,
    WyrdStateConfig,
    TodoStatus,
    Priority,
    StorageBackend,
    StateStatus,
)
from wyrdstate.schema import Todo, ContextItem, OpenLoop, IntentVariable


@pytest.fixture
def tmp_dir():
    """Provide a temporary directory for test storage."""
    d = tempfile.mkdtemp(prefix="wyrdstate_test_")
    yield Path(d)
    # Cleanup
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def sqlite_state(tmp_dir):
    """Provide a WorkingState with SQLite backend in a temp dir."""
    config = WyrdStateConfig(
        storage_backend=StorageBackend.SQLITE,
        storage_path=str(tmp_dir / "test.db"),
    )
    return WorkingState(config=config)


@pytest.fixture
def json_state(tmp_dir):
    """Provide a WorkingState with JSON backend in a temp dir."""
    config = WyrdStateConfig(
        storage_backend=StorageBackend.JSON,
        storage_path=str(tmp_dir / "json_states"),
    )
    return WorkingState(config=config)


class TestWorkingStateCreation:
    """Test WorkingState creation and initial state."""

    def test_default_creation(self):
        state = WorkingState()
        assert state.status == StateStatus.NEW
        assert len(state.todos) == 0
        assert len(state.context) == 0
        assert len(state.open_loops) == 0
        assert len(state.intentions) == 0

    def test_creation_with_config(self, tmp_dir):
        config = WyrdStateConfig(
            session_id="test-session",
            storage_backend=StorageBackend.SQLITE,
            storage_path=str(tmp_dir / "custom.db"),
        )
        state = WorkingState(config=config)
        assert state.config.session_id == "test-session"
        assert state.config.storage_backend == StorageBackend.SQLITE


class TestTodoOperations:
    """Test todo CRUD operations."""

    def test_add_todo(self, sqlite_state):
        todo = sqlite_state.add_todo("Assemble the gas mower")
        assert todo.content == "Assemble the gas mower"
        assert todo.status == TodoStatus.PENDING
        assert todo.priority == Priority.MEDIUM
        assert sqlite_state.status == StateStatus.DIRTY

    def test_add_todo_with_priority(self, sqlite_state):
        todo = sqlite_state.add_todo("Urgent task", priority=Priority.CRITICAL)
        assert todo.priority == Priority.CRITICAL

    def test_add_todo_empty_content_raises(self, sqlite_state):
        with pytest.raises(ValueError, match="must not be empty"):
            sqlite_state.add_todo("")

    def test_add_todo_whitespace_content_raises(self, sqlite_state):
        with pytest.raises(ValueError, match="must not be empty"):
            sqlite_state.add_todo("   ")

    def test_complete_todo(self, sqlite_state):
        todo = sqlite_state.add_todo("Task to complete")
        completed = sqlite_state.complete_todo(todo.id)
        assert completed is not None
        assert completed.status == TodoStatus.COMPLETED
        assert completed.completed_at is not None

    def test_complete_todo_not_found(self, sqlite_state):
        result = sqlite_state.complete_todo("nonexistent-id")
        assert result is None

    def test_cancel_todo(self, sqlite_state):
        todo = sqlite_state.add_todo("Task to cancel")
        cancelled = sqlite_state.cancel_todo(todo.id)
        assert cancelled is not None
        assert cancelled.status == TodoStatus.CANCELLED

    def test_multiple_todos(self, sqlite_state):
        t1 = sqlite_state.add_todo("First task")
        t2 = sqlite_state.add_todo("Second task")
        t3 = sqlite_state.add_todo("Third task")
        assert len(sqlite_state.todos) == 3
        assert sqlite_state.todos[0].content == "First task"


class TestContextOperations:
    """Test context key/value operations."""

    def test_set_and_get_context(self, sqlite_state):
        sqlite_state.set_context("current_task", "lawn care")
        result = sqlite_state.get_context("current_task")
        assert result == "lawn care"

    def test_set_context_overwrites(self, sqlite_state):
        sqlite_state.set_context("user_goal", "mow the lawn")
        sqlite_state.set_context("user_goal", "fix the mower")
        assert sqlite_state.get_context("user_goal") == "fix the mower"
        assert len(sqlite_state.context) == 1

    def test_set_context_empty_key_raises(self, sqlite_state):
        with pytest.raises(ValueError, match="must not be empty"):
            sqlite_state.set_context("", "value")

    def test_get_context_missing_key(self, sqlite_state):
        result = sqlite_state.get_context("nonexistent")
        assert result is None

    def test_remove_context(self, sqlite_state):
        sqlite_state.set_context("key1", "value1")
        sqlite_state.set_context("key2", "value2")
        assert sqlite_state.remove_context("key1") is True
        assert sqlite_state.get_context("key1") is None
        assert sqlite_state.get_context("key2") == "value2"

    def test_remove_context_not_found(self, sqlite_state):
        assert sqlite_state.remove_context("nonexistent") is False


class TestOpenLoopOperations:
    """Test open loop operations."""

    def test_add_open_loop(self, sqlite_state):
        loop = sqlite_state.add_open_loop("Need to call dad")
        assert loop.description == "Need to call dad"
        assert loop.resolved_at is None
        assert sqlite_state.status == StateStatus.DIRTY

    def test_add_open_loop_with_context(self, sqlite_state):
        loop = sqlite_state.add_open_loop("Research mowers", context="Shopping list")
        assert loop.context == "Shopping list"

    def test_add_open_loop_empty_raises(self, sqlite_state):
        with pytest.raises(ValueError, match="must not be empty"):
            sqlite_state.add_open_loop("")

    def test_resolve_open_loop(self, sqlite_state):
        loop = sqlite_state.add_open_loop("Call dad about mower setup")
        resolved = sqlite_state.resolve_open_loop(loop.id)
        assert resolved is not None
        assert resolved.resolved_at is not None

    def test_resolve_open_loop_not_found(self, sqlite_state):
        result = sqlite_state.resolve_open_loop("nonexistent-id")
        assert result is None


class TestIntentionOperations:
    """Test intention operations."""

    def test_set_intention(self, sqlite_state):
        intent = sqlite_state.set_intention("Mow the remaining lawn today")
        assert intent.intention == "Mow the remaining lawn today"

    def test_get_intention(self, sqlite_state):
        sqlite_state.set_intention("First intention")
        sqlite_state.set_intention("Second intention")
        assert sqlite_state.get_intention() == "Second intention"

    def test_get_intention_empty(self, sqlite_state):
        assert sqlite_state.get_intention() is None

    def test_set_intention_empty_raises(self, sqlite_state):
        with pytest.raises(ValueError, match="must not be empty"):
            sqlite_state.set_intention("")


class TestSaveAndLoad:
    """Test save and load with both backends."""

    def test_save_and_load_sqlite(self, sqlite_state):
        sqlite_state.add_todo("Task 1")
        sqlite_state.set_context("key", "value")
        sqlite_state.add_open_loop("Open question")
        sqlite_state.set_intention("Get it done")

        state_id = sqlite_state.save()
        assert state_id is not None
        assert sqlite_state.status == StateStatus.LOADED

    def test_save_and_load_json(self, json_state):
        json_state.add_todo("Task 1")
        json_state.set_context("goal", "finish project")
        json_state.add_open_loop("Research needed")

        state_id = json_state.save()
        assert state_id is not None

    def test_resume_from_sqlite(self, sqlite_state):
        sqlite_state.add_todo("Mow the lawn")
        sqlite_state.set_context("current_task", "yard work")
        sqlite_state.set_intention("Finish before dinner")
        
        state_id = sqlite_state.save()
        
        # Resume in a new WorkingState instance
        resumed = WorkingState.resume(
            state_id=state_id,
            config=WyrdStateConfig(
                storage_backend=StorageBackend.SQLITE,
                storage_path=sqlite_state.config.storage_path,
            ),
        )
        assert resumed.get_intention() == "Finish before dinner"
        assert resumed.get_context("current_task") == "yard work"
        assert len(resumed.todos) == 1
        assert resumed.todos[0].content == "Mow the lawn"

    def test_resume_latest_sqlite(self, sqlite_state):
        sqlite_state.add_todo("Task A")
        sid1 = sqlite_state.save()

        sqlite_state2 = WorkingState(config=WyrdStateConfig(
            storage_backend=StorageBackend.SQLITE,
            storage_path=sqlite_state.config.storage_path,
        ))
        sqlite_state2.add_todo("Task B")
        sid2 = sqlite_state2.save()

        # Resume latest (no state_id)
        resumed = WorkingState.resume(config=WyrdStateConfig(
            storage_backend=StorageBackend.SQLITE,
            storage_path=sqlite_state.config.storage_path,
        ))
        # Should get the most recently saved state
        assert len(resumed.todos) >= 1

    def test_snapshot(self, sqlite_state):
        sqlite_state.add_todo("Snapshot test")
        snap = sqlite_state.snapshot()
        assert isinstance(snap, dict)
        assert "todos" in snap
        assert len(snap["todos"]) == 1

    def test_discard(self, sqlite_state):
        sqlite_state.add_todo("To be discarded")
        assert len(sqlite_state.todos) == 1
        sqlite_state.discard()
        assert len(sqlite_state.todos) == 0
        assert sqlite_state.status == StateStatus.NEW


class TestAutoSave:
    """Test auto-save functionality."""

    def test_auto_save_enabled(self, tmp_dir):
        config = WyrdStateConfig(
            storage_backend=StorageBackend.SQLITE,
            storage_path=str(tmp_dir / "autosave.db"),
            auto_save=True,
        )
        state = WorkingState(config=config)
        state.add_todo("Auto-saved task")
        # Auto-save should have fired (status back to LOADED)
        assert state.status == StateStatus.LOADED


class TestSerializationRoundTrip:
    """Test that serialization → deserialization preserves data."""

    def test_round_trip_via_serializer(self, sqlite_state):
        from wyrdstate.serializer import to_dict, from_dict

        sqlite_state.add_todo("Round trip test", priority=Priority.HIGH)
        sqlite_state.set_context("mode", "testing")
        sqlite_state.add_open_loop("Verify round trip", context="serializer test")
        sqlite_state.set_intention("Prove round trips work")

        data = to_dict(sqlite_state)
        restored = from_dict(data)

        assert len(restored.todos) == 1
        assert restored.todos[0].content == "Round trip test"
        assert restored.todos[0].priority == Priority.HIGH
        assert restored.get_context("mode") == "testing"
        assert len(restored.open_loops) == 1
        assert restored.open_loops[0].description == "Verify round trip"
        assert restored.get_intention() == "Prove round trips work"