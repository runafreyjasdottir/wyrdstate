"""Tests for WyrdState storage backends."""

import json
import tempfile
from pathlib import Path
import pytest

from wyrdstate.storage import SQLiteStorage, JSONStorage
from wyrdstate.exceptions import StateNotFoundError, StorageWriteError


@pytest.fixture
def tmp_dir():
    d = tempfile.mkdtemp(prefix="wyrdstate_storage_test_")
    yield Path(d)
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def sqlite_backend(tmp_dir):
    backend = SQLiteStorage(path=tmp_dir / "test.db")
    yield backend
    backend.close()


@pytest.fixture
def json_backend(tmp_dir):
    backend = JSONStorage(path=tmp_dir / "json_states")
    yield backend


def _sample_payload(state_id="test-state"):
    return {
        "schema_version": 1,
        "session_id": "test-session",
        "state_status": "loaded",
        "id": state_id,
        "created_at": "2026-05-08T12:00:00+00:00",
        "updated_at": "2026-05-08T12:00:00+00:00",
        "config": {
            "session_id": "test-session",
            "storage_backend": "sqlite",
            "storage_path": None,
            "schema_version": 1,
            "auto_save": False,
            "max_context_entries": 1024,
        },
        "todos": [
            {"id": "t1", "content": "Test task", "status": "pending", "priority": "medium",
             "created_at": "2026-05-08T12:00:00+00:00", "completed_at": None}
        ],
        "context": [
            {"id": "c1", "key": "goal", "value": "testing", "metadata": {},
             "created_at": "2026-05-08T12:00:00+00:00"}
        ],
        "open_loops": [],
        "intentions": [],
    }


class TestSQLiteStorage:
    """Test SQLite storage backend."""

    def test_save_and_load(self, sqlite_backend):
        payload = _sample_payload()
        sqlite_backend.save("test-id-1", payload)
        loaded = sqlite_backend.load("test-id-1")
        assert loaded["session_id"] == "test-session"
        assert len(loaded["todos"]) == 1

    def test_load_not_found(self, sqlite_backend):
        with pytest.raises(StateNotFoundError):
            sqlite_backend.load("nonexistent-id")

    def test_load_latest(self, sqlite_backend):
        import time
        payload1 = _sample_payload("state-1")
        sqlite_backend.save("state-1", payload1)
        time.sleep(0.01)  # ensure different timestamps
        payload2 = _sample_payload("state-2")
        sqlite_backend.save("state-2", payload2)
        
        latest = sqlite_backend.load_latest()
        assert latest["id"] == "state-2"

    def test_delete(self, sqlite_backend):
        payload = _sample_payload()
        sqlite_backend.save("delete-me", payload)
        sqlite_backend.delete("delete-me")
        with pytest.raises(StateNotFoundError):
            sqlite_backend.load("delete-me")

    def test_list_states(self, sqlite_backend):
        for i in range(3):
            payload = _sample_payload(f"state-{i}")
            sqlite_backend.save(f"state-{i}", payload)
        states = sqlite_backend.list_states()
        assert len(states) == 3

    def test_save_overwrite(self, sqlite_backend):
        payload1 = _sample_payload()
        payload1["session_id"] = "original"
        sqlite_backend.save("overwrite-test", payload1)

        payload2 = _sample_payload()
        payload2["session_id"] = "updated"
        sqlite_backend.save("overwrite-test", payload2)

        loaded = sqlite_backend.load("overwrite-test")
        assert loaded["session_id"] == "updated"

    def test_load_latest_empty(self, sqlite_backend):
        with pytest.raises(StateNotFoundError):
            sqlite_backend.load_latest()


class TestJSONStorage:
    """Test JSON storage backend."""

    def test_save_and_load(self, json_backend):
        payload = _sample_payload()
        json_backend.save("test-id-json", payload)
        loaded = json_backend.load("test-id-json")
        assert loaded["session_id"] == "test-session"

    def test_load_not_found(self, json_backend):
        with pytest.raises(StateNotFoundError):
            json_backend.load("nonexistent-id")

    def test_load_latest(self, json_backend):
        import time
        payload1 = _sample_payload("json-state-1")
        payload1["updated_at"] = "2026-05-08T10:00:00+00:00"
        json_backend.save("json-state-1", payload1)
        time.sleep(0.01)

        payload2 = _sample_payload("json-state-2")
        payload2["updated_at"] = "2026-05-08T11:00:00+00:00"
        json_backend.save("json-state-2", payload2)

        latest = json_backend.load_latest()
        assert latest["id"] == "json-state-2"

    def test_delete(self, json_backend):
        payload = _sample_payload()
        json_backend.save("delete-json", payload)
        json_backend.delete("delete-json")
        with pytest.raises(StateNotFoundError):
            json_backend.load("delete-json")

    def test_list_states(self, json_backend):
        for i in range(3):
            payload = _sample_payload(f"json-{i}")
            json_backend.save(f"json-{i}", payload)
        states = json_backend.list_states()
        assert len(states) == 3