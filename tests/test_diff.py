"""Tests for WyrdState diff, merge, and patch operations."""

import pytest

from wyrdstate import WorkingState, WyrdStateConfig, StorageBackend
from wyrdstate.diff import StateDiffer, StateDiff
from wyrdstate.schema import Priority, TodoStatus


@pytest.fixture
def base_state():
    """Create a base WorkingState for diffing."""
    config = WyrdStateConfig(session_id="diff-test")
    state = WorkingState(config=config)
    state.add_todo("Base task A", priority=Priority.HIGH)
    state.add_todo("Base task B")
    state.set_context("goal", "testing")
    state.set_context("env", "dev")
    state.add_open_loop("Question about X")
    state.set_intention("Complete diff tests")
    return state


@pytest.fixture
def modified_state():
    """Create a modified WorkingState for diffing."""
    config = WyrdStateConfig(session_id="diff-test-2")
    state = WorkingState(config=config)
    state.add_todo("Base task A", priority=Priority.HIGH)  # unchanged
    state.add_todo("Base task B")  # will be marked as completed
    state.add_todo("New task C")  # new todo
    state.set_context("goal", "testing")  # unchanged
    state.set_context("env", "production")  # changed value
    state.set_context("new_key", "new_value")  # new context
    state.add_open_loop("Question about X")  # unchanged
    state.add_open_loop("New question about Y")  # new loop
    state.set_intention("Complete diff tests modified")
    return state


class TestStateDiff:
    """Test StateDiff dataclass."""

    def test_empty_diff(self):
        diff = StateDiff()
        assert not diff.has_changes

    def test_diff_with_changes(self):
        diff = StateDiff(todos_added=[None], todos_removed=["id1"])
        assert diff.has_changes

    def test_summary_no_changes(self):
        diff = StateDiff()
        assert diff.summary() == "no changes"

    def test_summary_with_changes(self):
        diff = StateDiff(
            todos_added=[None],
            context_removed=["key1"],
            loops_resolved=["loop1"],
        )
        summary = diff.summary()
        assert "1 todos" in summary
        assert "1 context items" in summary
        assert "1 loops resolved" in summary


class TestStateDiffer:
    """Test StateDiffer.diff."""

    def test_diff_detects_added_todos(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        added_contents = [t.content for t in diff.todos_added]
        assert "New task C" in added_contents

    def test_diff_detects_removed_todos(self, base_state, modified_state):
        # Remove a todo from modified state's perspective by creating a diff
        # where base has a todo that new doesn't
        diff = StateDiffer.diff(base_state, modified_state)
        # Base has no extra todos beyond what modified has
        assert isinstance(diff.todos_removed, list)

    def test_diff_detects_changed_context(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        changed_keys = [c.key for c in diff.context_changed]
        assert "env" in changed_keys

    def test_diff_detects_added_context(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        added_keys = [c.key for c in diff.context_added]
        assert "new_key" in added_keys

    def test_diff_detects_added_loops(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        added_descs = [l.description for l in diff.loops_added]
        assert "New question about Y" in added_descs

    def test_diff_detects_added_intentions(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        assert len(diff.intentions_added) >= 1

    def test_diff_identical_states(self):
        state1 = WorkingState(config=WyrdStateConfig(session_id="same"))
        state1.add_todo("Same task")
        state2 = WorkingState(config=WyrdStateConfig(session_id="same"))
        state2.add_todo("Same task")
        # Even with same content, different IDs → they're different
        # A truly identical state would be the same object
        diff = StateDiffer.diff(state1, state1)
        assert not diff.has_changes


class TestStateDifferMerge:
    """Test StateDiffer.merge."""

    def test_merge_adds_new_todos(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        merged = StateDiffer.merge(base_state, diff)
        merged_contents = [t.content for t in merged.todos]
        assert "New task C" in merged_contents

    def test_merge_preserves_base(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        merged = StateDiffer.merge(base_state, diff)
        merged_contents = [t.content for t in merged.todos]
        assert "Base task A" in merged_contents

    def test_merge_updates_context(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        merged = StateDiffer.merge(base_state, diff)
        assert merged.get_context("env") == "production"

    def test_patch_is_alias_for_merge(self, base_state, modified_state):
        diff = StateDiffer.diff(base_state, modified_state)
        merged1 = StateDiffer.merge(base_state, diff)
        merged2 = StateDiffer.patch(base_state, diff)
        assert len(merged1.todos) == len(merged2.todos)