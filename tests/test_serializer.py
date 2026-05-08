"""Tests for WyrdState serialization and deserialization."""

import json
import pytest

from wyrdstate.serializer import (
    to_dict,
    from_dict,
    to_json,
    from_json,
    migrate,
    CURRENT_SCHEMA_VERSION,
)
from wyrdstate import WorkingState, WyrdStateConfig, StorageBackend, StateStatus
from wyrdstate.schema import Todo, ContextItem, OpenLoop, IntentVariable, Priority, TodoStatus


@pytest.fixture
def sample_state():
    """Create a WorkingState with all data types populated."""
    config = WyrdStateConfig(session_id="ser-test")
    state = WorkingState(config=config)
    state.add_todo("Task A", priority=Priority.HIGH)
    state.add_todo("Task B")
    state.set_context("goal", "test serialization")
    state.set_context("mode", "debug")
    state.add_open_loop("Question 1", context="research needed")
    state.set_intention("Finish the serialization tests")
    return state


class TestToDict:
    """Test serialisation to dict."""

    def test_round_trip(self, sample_state):
        data = to_dict(sample_state)
        assert isinstance(data, dict)
        assert data["schema_version"] == 1
        assert len(data["todos"]) == 2
        assert len(data["context"]) == 2
        assert len(data["open_loops"]) == 1
        assert len(data["intentions"]) == 1

    def test_json_round_trip(self, sample_state):
        json_str = to_json(sample_state)
        assert isinstance(json_str, str)
        parsed = json.loads(json_str)
        assert "todos" in parsed
        assert "context" in parsed


class TestFromDict:
    """Test deserialisation from dict."""

    def test_from_dict(self, sample_state):
        data = to_dict(sample_state)
        restored = from_dict(data)
        assert len(restored.todos) == 2
        assert restored.todos[0].content == "Task A"
        assert restored.todos[0].priority == Priority.HIGH

    def test_from_json(self, sample_state):
        json_str = to_json(sample_state)
        restored = from_json(json_str)
        assert len(restored.todos) == 2

    def test_from_dict_preserves_context(self, sample_state):
        data = to_dict(sample_state)
        restored = from_dict(data)
        assert restored.get_context("goal") == "test serialization"
        assert restored.get_context("mode") == "debug"


class TestMigration:
    """Test schema migration."""

    def test_migrate_v0_to_v1(self):
        data = {"todos": [], "context": [], "open_loops": [], "intentions": []}
        migrated = migrate(data, target_version=1)
        assert migrated["schema_version"] == 1
        assert "state_status" in migrated

    def test_migrate_already_current(self):
        data = {"schema_version": 1, "todos": [], "context": [], "open_loops": [], "intentions": []}
        migrated = migrate(data, target_version=1)
        assert migrated["schema_version"] == 1

    def test_migrate_preserves_data(self):
        data = {
            "schema_version": 0,
            "todos": [{"id": "t1", "content": "Preserved", "status": "pending", "priority": "medium",
                        "created_at": "2026-01-01T00:00:00Z", "completed_at": None}],
            "context": [],
            "open_loops": [],
            "intentions": [],
        }
        migrated = migrate(data, target_version=1)
        assert len(migrated["todos"]) == 1
        assert migrated["todos"][0]["content"] == "Preserved"