"""Tests for CourseSearchTool.execute (search_tools.py).

Unit tests drive execute() with a StubVectorStore so we control exactly what
search() returns. Two integration tests use the real ChromaDB + real config to
expose the MAX_RESULTS=0 bug.
"""

import pytest

from config import config
from search_tools import CourseSearchTool, ToolManager

# --------------------------------------------------------------------------- #
# Unit tests: execute() output shaping (stubbed vector store)
# --------------------------------------------------------------------------- #


def test_execute_formats_populated_results(stub_store_populated):
    tool = CourseSearchTool(stub_store_populated)
    out = tool.execute(query="computer use")

    # Each result is rendered with a [Course - Lesson N] header + content
    assert "[Computer Use Course - Lesson 7]" in out
    assert "Chunk about computer use." in out
    assert "[Computer Use Course - Lesson 8]" in out


def test_execute_sets_last_sources_with_text_and_link(stub_store_populated):
    tool = CourseSearchTool(stub_store_populated)
    tool.execute(query="computer use")

    assert tool.last_sources == [
        {
            "text": "Computer Use Course - Lesson 7",
            "link": "https://example.test/Computer Use Course/lesson/7",
        },
        {
            "text": "Computer Use Course - Lesson 8",
            "link": "https://example.test/Computer Use Course/lesson/8",
        },
    ]


def test_execute_returns_error_string_when_search_errors(stub_store_error):
    tool = CourseSearchTool(stub_store_error)
    out = tool.execute(query="anything")

    # The raw error string is surfaced; sources are left untouched.
    assert out == "Search error: something went wrong"
    assert tool.last_sources == []


def test_execute_returns_no_content_message_when_empty(stub_store_empty):
    tool = CourseSearchTool(stub_store_empty)
    out = tool.execute(query="anything")

    assert out == "No relevant content found."
    assert tool.last_sources == []


def test_execute_empty_message_includes_filter_info(stub_store_empty):
    tool = CourseSearchTool(stub_store_empty)
    out = tool.execute(query="x", course_name="MCP", lesson_number=3)

    assert "in course 'MCP'" in out
    assert "in lesson 3" in out


def test_execute_forwards_filters_to_store(stub_store_populated):
    tool = CourseSearchTool(stub_store_populated)
    tool.execute(query="q", course_name="MCP", lesson_number=2)

    call = stub_store_populated.search_calls[-1]
    assert call["query"] == "q"
    assert call["course_name"] == "MCP"
    assert call["lesson_number"] == 2


# --------------------------------------------------------------------------- #
# Config sentinel + integration: reveals MAX_RESULTS=0 bug
# --------------------------------------------------------------------------- #


def test_config_max_results_is_positive():
    """MAX_RESULTS must be a positive integer or every content search breaks.

    This fails while config.py has MAX_RESULTS = 0 and passes once fixed.
    """
    assert config.MAX_RESULTS > 0, (
        f"MAX_RESULTS is {config.MAX_RESULTS}; ChromaDB rejects n_results <= 0, "
        "so all content searches fail."
    )


def test_execute_against_real_store_returns_content(real_vector_store):
    """A real content search must return actual material, not a limit error.

    Fails while MAX_RESULTS=0 (execute returns the ChromaDB
    'Number of requested results 0' error); passes once MAX_RESULTS>0.
    """
    tool = CourseSearchTool(real_vector_store)
    out = tool.execute(query="computer use")

    assert (
        "Number of requested results" not in out
    ), f"Search returned a limit error instead of content: {out!r}"
    assert "No relevant content found" not in out
    assert len(tool.last_sources) > 0


# --------------------------------------------------------------------------- #
# ToolManager source accumulation across (multi-round) executions
# --------------------------------------------------------------------------- #


class _StubTool:
    """A registerable tool whose execute() yields scripted (result, sources).

    `script` is a list of (return_string, sources_list) or an Exception to raise,
    consumed one entry per execute() call.
    """

    def __init__(self, name, script):
        self._name = name
        self._script = list(script)
        self._i = 0
        self.last_sources = []

    def get_tool_definition(self):
        return {
            "name": self._name,
            "description": "stub",
            "input_schema": {"type": "object", "properties": {}},
        }

    def execute(self, **kwargs):
        step = self._script[self._i]
        self._i += 1
        if isinstance(step, Exception):
            raise step
        result, sources = step
        self.last_sources = list(sources)
        return result


S1 = {"text": "Course A - Lesson 1", "link": "https://x/a/1"}
S2 = {"text": "Course B - Lesson 2", "link": "https://x/b/2"}


def test_sources_accumulate_across_two_tools_in_order():
    mgr = ToolManager()
    mgr.register_tool(_StubTool("tool_a", [("RA", [S1])]))
    mgr.register_tool(_StubTool("tool_b", [("RB", [S2])]))

    mgr.execute_tool("tool_a")
    mgr.execute_tool("tool_b")

    assert mgr.get_last_sources() == [S1, S2]


def test_same_tool_twice_keeps_both_rounds_sources():
    """A tool run twice must not lose round 1's sources to round 2's overwrite."""
    mgr = ToolManager()
    mgr.register_tool(_StubTool("tool_a", [("R1", [S1]), ("R2", [S2])]))

    mgr.execute_tool("tool_a")
    mgr.execute_tool("tool_a")

    assert mgr.get_last_sources() == [S1, S2]


def test_duplicate_sources_are_deduped():
    mgr = ToolManager()
    mgr.register_tool(_StubTool("tool_a", [("R1", [S1]), ("R2", [S1])]))

    mgr.execute_tool("tool_a")
    mgr.execute_tool("tool_a")

    assert mgr.get_last_sources() == [S1]


def test_failed_execution_adds_no_stale_sources():
    """After a successful round, a failing round must not re-accumulate round 1's
    sources (verifies clear-before-execute) and adds nothing of its own."""
    mgr = ToolManager()
    mgr.register_tool(_StubTool("tool_a", [("R1", [S1]), RuntimeError("boom")]))

    mgr.execute_tool("tool_a")
    result = mgr.execute_tool("tool_a")

    assert result == "Tool 'tool_a' failed: boom"
    assert mgr.get_last_sources() == [S1]


def test_reset_sources_clears_accumulator():
    mgr = ToolManager()
    mgr.register_tool(_StubTool("tool_a", [("R1", [S1])]))
    mgr.execute_tool("tool_a")
    assert mgr.get_last_sources() == [S1]

    mgr.reset_sources()

    assert mgr.get_last_sources() == []
