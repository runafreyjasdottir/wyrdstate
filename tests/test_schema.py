"""Tests for WyrdState data models and enums."""

import pytest

from wyrdstate.schema import (
    Todo,
    ContextItem,
    OpenLoop,
    IntentVariable,
    TodoStatus,
    Priority,
    StorageBackend,
    StateStatus,
    _new_id,
    _now_iso,
)


class TestEnums:
    """Test enum values and membership."""

    def test_todo_status_values(self):
        assert TodoStatus.PENDING.value == "pending"
        assert TodoStatus.IN_PROGRESS.value == "in_progress"
        assert TodoStatus.COMPLETED.value == "completed"
        assert TodoStatus.CANCELLED.value == "cancelled"
        assert len(TodoStatus) == 4

    def test_priority_values(self):
        assert Priority.LOW.value == "low"
        assert Priority.MEDIUM.value == "medium"
        assert Priority.HIGH.value == "high"
        assert Priority.CRITICAL.value == "critical"
        assert len(Priority) == 4

    def test_storage_backend_values(self):
        assert StorageBackend.SQLITE.value == "sqlite"
        assert StorageBackend.JSON.value == "json"
        assert len(StorageBackend) == 2

    def test_state_status_values(self):
        assert StateStatus.NEW.value == "new"
        assert StateStatus.LOADED.value == "loaded"
        assert StateStatus.DIRTY.value == "dirty"
        assert len(StateStatus) == 3


class TestTodo:
    """Test Todo dataclass."""

    def test_default_creation(self):
        todo = Todo(content="Test task")
        assert todo.content == "Test task"
        assert todo.status == TodoStatus.PENDING
        assert todo.priority == Priority.MEDIUM
        assert todo.completed_at is None
        assert len(todo.id) > 0
        assert len(todo.created_at) > 0

    def test_custom_creation(self):
        todo = Todo(content="Urgent", priority=Priority.CRITICAL, status=TodoStatus.IN_PROGRESS)
        assert todo.content == "Urgent"
        assert todo.priority == Priority.CRITICAL
        assert todo.status == TodoStatus.IN_PROGRESS

    def test_frozen(self):
        todo = Todo(content="Immutable")
        with pytest.raises(AttributeError):
            todo.content = "Changed"

    def test_unique_ids(self):
        t1 = Todo(content="Task 1")
        t2 = Todo(content="Task 2")
        assert t1.id != t2.id


class TestContextItem:
    """Test ContextItem dataclass."""

    def test_default_creation(self):
        item = ContextItem(key="goal", value="test value")
        assert item.key == "goal"
        assert item.value == "test value"
        assert item.metadata == {}

    def test_with_metadata(self):
        item = ContextItem(key="source", value="file.py", metadata={"line": 42})
        assert item.metadata["line"] == 42

    def test_frozen(self):
        item = ContextItem(key="k", value="v")
        with pytest.raises(AttributeError):
            item.key = "new_key"


class TestOpenLoop:
    """Test OpenLoop dataclass."""

    def test_default_creation(self):
        loop = OpenLoop(description="Unresolved question")
        assert loop.description == "Unresolved question"
        assert loop.context == ""
        assert loop.resolved_at is None

    def test_with_context(self):
        loop = OpenLoop(description="Task", context="Additional info")
        assert loop.context == "Additional info"

    def test_frozen(self):
        loop = OpenLoop(description="Unchangeable")
        with pytest.raises(AttributeError):
            loop.description = "Changed"


class TestIntentVariable:
    """Test IntentVariable dataclass."""

    def test_default_creation(self):
        intent = IntentVariable(intention="Finish the project")
        assert intent.intention == "Finish the project"
        assert len(intent.timestamp) > 0

    def test_frozen(self):
        intent = IntentVariable(intention="Immutable")
        with pytest.raises(AttributeError):
            intent.intention = "Changed"


class TestHelpers:
    """Test module-level helper functions."""

    def test_new_id_uniqueness(self):
        ids = {_new_id() for _ in range(100)}
        assert len(ids) == 100

    def test_now_iso_format(self):
        ts = _now_iso()
        assert "T" in ts
        assert len(ts) > 10