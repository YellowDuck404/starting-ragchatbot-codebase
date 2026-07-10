"""Tests for AIGenerator (ai_generator.py) tool-calling behavior.

The Anthropic client is fully mocked (no network). We assert that the generator
correctly decides whether to call the search tool, executes it, and makes a
tools-free final call to produce the answer.
"""

from unittest.mock import MagicMock, patch

import pytest

from ai_generator import AIGenerator
from tests.helpers import make_response, text_block, tool_use_block


def _make_generator(mock_anthropic_cls):
    """Build an AIGenerator whose .client is a MagicMock."""
    mock_client = MagicMock()
    mock_anthropic_cls.return_value = mock_client
    gen = AIGenerator(api_key="test-key", model="test-model")
    return gen, mock_client


@patch("ai_generator.anthropic.Anthropic")
def test_direct_answer_does_not_call_tool(mock_anthropic_cls):
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.return_value = make_response(
        [text_block("Paris is the capital of France.")], stop_reason="end_turn"
    )
    tool_manager = MagicMock()

    answer = gen.generate_response(
        query="What is the capital of France?",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    assert answer == "Paris is the capital of France."
    tool_manager.execute_tool.assert_not_called()
    assert client.messages.create.call_count == 1


@patch("ai_generator.anthropic.Anthropic")
def test_tool_use_invokes_search_tool_then_answers(mock_anthropic_cls):
    gen, client = _make_generator(mock_anthropic_cls)
    # First call: model asks to use the search tool. Second call: final answer.
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "computer use"})],
            stop_reason="tool_use",
        ),
        make_response([text_block("Here is what the course covers.")], stop_reason="end_turn"),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "SEARCH RESULTS"

    answer = gen.generate_response(
        query="What does the course say about computer use?",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    # The tool was executed exactly once with the model's chosen args
    tool_manager.execute_tool.assert_called_once_with(
        "search_course_content", query="computer use"
    )
    # Two API calls: one with tools, one final without
    assert client.messages.create.call_count == 2
    assert answer == "Here is what the course covers."


@patch("ai_generator.anthropic.Anthropic")
def test_first_call_includes_tools_second_call_does_not(mock_anthropic_cls):
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "x"})],
            stop_reason="tool_use",
        ),
        make_response([text_block("final")], stop_reason="end_turn"),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "RESULTS"

    gen.generate_response(
        query="q",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    first_kwargs = client.messages.create.call_args_list[0].kwargs
    second_kwargs = client.messages.create.call_args_list[1].kwargs

    assert "tools" in first_kwargs
    assert first_kwargs["tool_choice"] == {"type": "auto"}
    # The final answer call must NOT offer tools, otherwise it could loop.
    assert "tools" not in second_kwargs


@patch("ai_generator.anthropic.Anthropic")
def test_returns_safe_text_when_content_empty(mock_anthropic_cls):
    """An empty content list must not crash with IndexError -> HTTP 500.

    Fails before hardening (bare response.content[0].text); passes after.
    """
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.return_value = make_response([], stop_reason="end_turn")

    answer = gen.generate_response(query="anything")

    assert isinstance(answer, str)  # a graceful fallback string, not a crash
