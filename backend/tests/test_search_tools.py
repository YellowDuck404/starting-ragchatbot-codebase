"""Tests for CourseSearchTool.execute (search_tools.py).

Unit tests drive execute() with a StubVectorStore so we control exactly what
search() returns. Two integration tests use the real ChromaDB + real config to
expose the MAX_RESULTS=0 bug.
"""

import pytest

from config import config
from search_tools import CourseSearchTool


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

    assert "Number of requested results" not in out, (
        f"Search returned a limit error instead of content: {out!r}"
    )
    assert "No relevant content found" not in out
    assert len(tool.last_sources) > 0
