"""Tests for RAGSystem content-query handling (rag_system.py).

These are integration tests: the RAGSystem is built with real components
(real ToolManager, CourseSearchTool, and the populated ChromaDB). Only the
Anthropic client is mocked, so the real tool path runs end to end.
"""

from unittest.mock import MagicMock

import pytest

from rag_system import RAGSystem
from tests.helpers import make_response, text_block, tool_use_block


def _build_rag_with_mocked_client(real_config, create_side_effect):
    """RAGSystem wired to real components but with a mocked Anthropic client."""
    rag = RAGSystem(real_config)
    mock_client = MagicMock()
    mock_client.messages.create.side_effect = create_side_effect
    rag.ai_generator.client = mock_client
    return rag


def test_content_query_populates_sources(real_config):
    """A content question must run the search tool and return real sources.

    The mock LLM asks for one search, then answers. The REAL search tool runs
    against the populated DB. Fails while MAX_RESULTS=0 (search errors -> no
    sources), passes once MAX_RESULTS>0.
    """
    side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "computer use"})],
            stop_reason="tool_use",
        ),
        make_response(
            [text_block("The course covers computer use.")], stop_reason="end_turn"
        ),
    ]
    rag = _build_rag_with_mocked_client(real_config, side_effect)

    answer, sources = rag.query("Tell me about computer use in the course.")

    assert answer == "The course covers computer use."
    assert len(sources) > 0, "content query returned no sources (search path is broken)"
    assert all("text" in s for s in sources)


def test_general_question_uses_no_tool(real_config):
    """A general question is answered directly, with no tool call and no sources."""
    side_effect = [
        make_response(
            [text_block("Python is a programming language.")], stop_reason="end_turn"
        ),
    ]
    rag = _build_rag_with_mocked_client(real_config, side_effect)

    answer, sources = rag.query("What is Python?")

    assert answer == "Python is a programming language."
    assert sources == []
    assert rag.ai_generator.client.messages.create.call_count == 1
