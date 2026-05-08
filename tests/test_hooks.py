"""Tests for WyrdState session lifecycle hooks."""

import pytest

from wyrdstate.hooks import SessionLifecycle
from wyrdstate import WorkingState


class TestSessionLifecycle:
    """Test SessionLifecycle hook registry."""

    def test_register_and_fire(self):
        lifecycle = SessionLifecycle()
        results = []
        lifecycle.register("on_save", lambda state: results.append("saved"))
        lifecycle.fire("on_save", None)
        assert results == ["saved"]

    def test_multiple_hooks(self):
        lifecycle = SessionLifecycle()
        results = []
        lifecycle.register("on_save", lambda state: results.append("first"))
        lifecycle.register("on_save", lambda state: results.append("second"))
        lifecycle.fire("on_save", None)
        assert results == ["first", "second"]

    def test_unregister(self):
        lifecycle = SessionLifecycle()
        results = []
        callback = lambda state: results.append("called")
        lifecycle.register("on_save", callback)
        lifecycle.unregister("on_save", callback)
        lifecycle.fire("on_save", None)
        assert results == []

    def test_unregister_nonexistent(self):
        lifecycle = SessionLifecycle()
        lifecycle.unregister("on_save", lambda state: None)  # Should not raise

    def test_fire_with_no_hooks(self):
        lifecycle = SessionLifecycle()
        lifecycle.fire("on_save", None)  # Should not raise

    def test_fire_swallows_exceptions(self):
        lifecycle = SessionLifecycle()
        def bad_hook(state):
            raise RuntimeError("Hook failed")
        lifecycle.register("on_save", bad_hook)
        lifecycle.register("on_save", lambda state: None)  # Should still run
        lifecycle.fire("on_save", None)  # Should not raise

    def test_register_non_callable_raises(self):
        lifecycle = SessionLifecycle()
        with pytest.raises(TypeError):
            lifecycle.register("on_save", "not_callable")

    def test_hooks_for(self):
        lifecycle = SessionLifecycle()
        cb1 = lambda state: None
        cb2 = lambda state: None
        lifecycle.register("on_save", cb1)
        lifecycle.register("on_save", cb2)
        hooks = lifecycle.hooks_for("on_save")
        assert len(hooks) == 2

    def test_events(self):
        lifecycle = SessionLifecycle()
        lifecycle.register("on_save", lambda s: None)
        lifecycle.register("on_resume", lambda s: None)
        events = lifecycle.events()
        assert "on_save" in events
        assert "on_resume" in events

    def test_repr(self):
        lifecycle = SessionLifecycle()
        lifecycle.register("on_save", lambda s: None)
        assert "on_save" in repr(lifecycle)

    def test_no_duplicate_registration(self):
        lifecycle = SessionLifecycle()
        call_count = [0]
        def hook(state):
            call_count[0] += 1
        lifecycle.register("on_save", hook)
        lifecycle.register("on_save", hook)  # Duplicate
        lifecycle.fire("on_save", None)
        assert call_count[0] == 1  # Called only once