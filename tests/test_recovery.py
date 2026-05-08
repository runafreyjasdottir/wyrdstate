"""Tests for WyrdState self-healing, validation, and recovery."""

import json
import pytest

from wyrdstate.recovery import SelfHealer, ValidationResult
from wyrdstate import WorkingState, WyrdStateConfig, StorageBackend


class TestValidationResult:
    """Test ValidationResult dataclass."""

    def test_valid_result(self):
        result = ValidationResult()
        assert result.valid is True
        assert len(result.errors) == 0

    def test_add_error(self):
        result = ValidationResult()
        result.add_error("Something broke")
        assert result.valid is False
        assert "Something broke" in result.errors

    def test_add_warning(self):
        result = ValidationResult()
        result.add_warning("Minor issue")
        assert result.valid is True
        assert "Minor issue" in result.warnings

    def test_str_valid(self):
        result = ValidationResult()
        assert str(result) == "VALID"

    def test_str_invalid(self):
        result = ValidationResult()
        result.add_error("Error 1")
        result.add_warning("Warning 1")
        text = str(result)
        assert "INVALID" in text
        assert "Errors: 1" in text


class TestValidate:
    """Test SelfHealer.validate."""

    def test_valid_payload(self):
        payload = {
            "schema_version": 1,
            "todos": [{"id": "t1", "content": "Task", "status": "pending", "priority": "medium",
                        "created_at": "2026-01-01", "completed_at": None}],
            "context": [{"id": "c1", "key": "goal", "value": "test", "metadata": {}, "created_at": "2026-01-01"}],
            "open_loops": [{"id": "l1", "description": "Question", "context": "", "created_at": "2026-01-01", "resolved_at": None}],
            "intentions": [{"id": "i1", "intention": "Test", "timestamp": "2026-01-01"}],
        }
        result = SelfHealer.validate(payload)
        assert result.valid

    def test_missing_required_keys(self):
        payload = {"todos": []}
        result = SelfHealer.validate(payload)
        assert not result.valid
        assert len(result.errors) >= 3  # missing context, open_loops, intentions

    def test_invalid_schema_version(self):
        payload = {
            "schema_version": "not_a_number",
            "todos": [], "context": [], "open_loops": [], "intentions": [],
        }
        result = SelfHealer.validate(payload)
        assert not result.valid

    def test_future_schema_version_warning(self):
        payload = {
            "schema_version": 999,
            "todos": [], "context": [], "open_loops": [], "intentions": [],
        }
        result = SelfHealer.validate(payload)
        assert result.valid  # warnings don't invalidate
        assert len(result.warnings) > 0

    def test_empty_todo_content(self):
        payload = {
            "schema_version": 1,
            "todos": [{"id": "t1", "content": "", "status": "pending", "priority": "medium",
                        "created_at": "2026-01-01", "completed_at": None}],
            "context": [], "open_loops": [], "intentions": [],
        }
        result = SelfHealer.validate(payload)
        assert not result.valid

    def test_empty_context_key(self):
        payload = {
            "schema_version": 1,
            "todos": [],
            "context": [{"id": "c1", "key": "", "value": "test", "metadata": {}, "created_at": "2026-01-01"}],
            "open_loops": [], "intentions": [],
        }
        result = SelfHealer.validate(payload)
        assert not result.valid

    def test_non_list_fields(self):
        payload = {
            "schema_version": 1,
            "todos": "not a list",
            "context": [], "open_loops": [], "intentions": [],
        }
        result = SelfHealer.validate(payload)
        assert not result.valid


class TestRecover:
    """Test SelfHealer.recover."""

    def test_recover_valid_payload(self):
        payload = {
            "schema_version": 1,
            "session_id": "test",
            "todos": [{"id": "t1", "content": "Valid task", "status": "pending",
                        "priority": "medium", "created_at": "2026-01-01", "completed_at": None}],
            "context": [{"id": "c1", "key": "goal", "value": "test", "metadata": {},
                          "created_at": "2026-01-01"}],
            "open_loops": [{"id": "l1", "description": "Question", "context": "",
                           "created_at": "2026-01-01", "resolved_at": None}],
            "intentions": [{"id": "i1", "intention": "Recover", "timestamp": "2026-01-01"}],
        }
        state = SelfHealer.recover(payload)
        assert len(state.todos) == 1
        assert state.todos[0].content == "Valid task"

    def test_recover_filters_invalid_todos(self):
        payload = {
            "schema_version": 1,
            "todos": [
                {"id": "t1", "content": "Valid", "status": "pending", "priority": "medium",
                 "created_at": "2026-01-01", "completed_at": None},
                {"id": "t2", "content": "", "status": "pending", "priority": "medium",
                 "created_at": "2026-01-01", "completed_at": None},
            ],
            "context": [], "open_loops": [], "intentions": [],
        }
        state = SelfHealer.recover(payload)
        assert len(state.todos) == 1
        assert state.todos[0].content == "Valid"

    def test_recover_empty_on_total_corruption(self):
        payload = {}  # Completely broken
        state = SelfHealer.recover(payload)
        assert len(state.todos) == 0
        assert state is not None

    def test_recover_adds_missing_keys(self):
        payload = {
            "schema_version": 1,
            "todos": [],
        }
        state = SelfHealer.recover(payload)
        assert state is not None
        assert len(state.todos) == 0