"""Tests for AIGenerator (ai_generator.py) sequential tool-calling behavior.

The Anthropic client is fully mocked (no network). Tests assert EXTERNAL
behavior only: how many messages.create calls happen, whether a given call
carried tools, which tools were executed with which args and in what order,
the messages payload sent to the API, and the final returned string.

Sequential design: up to MAX_TOOL_ROUNDS (2) tool-bearing rounds, each a
separate API request; a final tools-omitted synthesis call runs only when the
loop is exhausted or a tool fails.
"""

from unittest.mock import MagicMock, patch, call

import pytest

from ai_generator import AIGenerator
from tests.helpers import make_response, text_block, tool_use_block


def _make_generator(mock_anthropic_cls):
    """Build an AIGenerator whose .client is a MagicMock."""
    mock_client = MagicMock()
    mock_anthropic_cls.return_value = mock_client
    gen = AIGenerator(api_key="test-key", model="test-model")
    return gen, mock_client


# --------------------------------------------------------------------------- #
# No tool / single round (backward compatible)
# --------------------------------------------------------------------------- #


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
    # Round 1 asks for the search tool; round 2 returns the answer (no synthesis call).
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "computer use"})],
            stop_reason="tool_use",
        ),
        make_response(
            [text_block("Here is what the course covers.")], stop_reason="end_turn"
        ),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "SEARCH RESULTS"

    answer = gen.generate_response(
        query="What does the course say about computer use?",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    tool_manager.execute_tool.assert_called_once_with(
        "search_course_content", query="computer use"
    )
    assert client.messages.create.call_count == 2
    assert answer == "Here is what the course covers."


@patch("ai_generator.anthropic.Anthropic")
def test_single_round_second_call_still_offers_tools(mock_anthropic_cls):
    """After one tool round, the follow-up call must STILL offer tools so Claude
    can choose a second round. (This is the behavior change vs the old design.)"""
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "x"})],
            stop_reason="tool_use",
        ),
        make_response([text_block("answer")], stop_reason="end_turn"),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "RESULTS"

    gen.generate_response(
        query="q",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    assert client.messages.create.call_count == 2
    second_kwargs = client.messages.create.call_args_list[1].kwargs
    assert "tools" in second_kwargs  # round 2 is tool-bearing, not a synthesis call


# --------------------------------------------------------------------------- #
# Two sequential rounds
# --------------------------------------------------------------------------- #


@patch("ai_generator.anthropic.Anthropic")
def test_rounds_offer_tools_synthesis_omits_them(mock_anthropic_cls):
    """Each tool round offers tools; the final synthesis call omits them."""
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [
                tool_use_block(
                    "get_course_outline", {"course_title": "MCP"}, block_id="r1"
                )
            ],
            stop_reason="tool_use",
        ),
        make_response(
            [
                tool_use_block(
                    "search_course_content", {"query": "handlers"}, block_id="r2"
                )
            ],
            stop_reason="tool_use",
        ),
        make_response([text_block("FINAL")], stop_reason="end_turn"),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.side_effect = ["OUTLINE", "SEARCH"]

    gen.generate_response(
        query="compare",
        tools=[{"name": "get_course_outline"}, {"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    calls = client.messages.create.call_args_list
    assert client.messages.create.call_count == 3
    assert "tools" in calls[0].kwargs
    assert calls[0].kwargs["tool_choice"] == {"type": "auto"}
    assert "tools" in calls[1].kwargs  # round 2 still offers tools
    assert "tools" not in calls[2].kwargs  # synthesis call omits tools


@patch("ai_generator.anthropic.Anthropic")
def test_two_round_example_flow(mock_anthropic_cls):
    """The target example: outline (round 1) -> search (round 2) -> answer."""
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [
                tool_use_block(
                    "get_course_outline", {"course_title": "MCP"}, block_id="r1"
                )
            ],
            stop_reason="tool_use",
        ),
        make_response(
            [
                tool_use_block(
                    "search_course_content",
                    {"query": "handlers", "course_name": "MCP"},
                    block_id="r2",
                )
            ],
            stop_reason="tool_use",
        ),
        make_response([text_block("FINAL")], stop_reason="end_turn"),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.side_effect = ["OUTLINE", "SEARCH"]

    answer = gen.generate_response(
        query="Find a course covering the same topic as lesson 4 of MCP",
        tools=[{"name": "get_course_outline"}, {"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    # Both tools executed, correct args, in order
    assert tool_manager.execute_tool.call_args_list == [
        call("get_course_outline", course_title="MCP"),
        call("search_course_content", query="handlers", course_name="MCP"),
    ]
    assert client.messages.create.call_count == 3
    assert answer == "FINAL"


@patch("ai_generator.anthropic.Anthropic")
def test_stops_after_two_rounds(mock_anthropic_cls):
    """Even if the model keeps asking for tools, only 2 tool rounds execute."""
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "a"}, block_id="r1")],
            stop_reason="tool_use",
        ),
        make_response(
            [tool_use_block("search_course_content", {"query": "b"}, block_id="r2")],
            stop_reason="tool_use",
        ),
        # Synthesis call: model still returns a tool_use, but with no tools offered
        # the loop is already over, so this is never executed.
        make_response(
            [tool_use_block("search_course_content", {"query": "c"}, block_id="r3")],
            stop_reason="tool_use",
        ),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "RESULTS"

    answer = gen.generate_response(
        query="q",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    assert tool_manager.execute_tool.call_count == 2  # not 3
    assert client.messages.create.call_count == 3  # 2 rounds + synthesis
    assert isinstance(answer, str)  # fallback (synthesis had no text)


# --------------------------------------------------------------------------- #
# Tool failure -> graceful termination (condition c)
# --------------------------------------------------------------------------- #


@patch("ai_generator.anthropic.Anthropic")
def test_tool_failure_terminates_gracefully(mock_anthropic_cls):
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("search_course_content", {"query": "x"}, block_id="r1")],
            stop_reason="tool_use",
        ),
        make_response(
            [text_block("Sorry, that search failed.")], stop_reason="end_turn"
        ),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "Tool 'search_course_content' failed: boom"

    answer = gen.generate_response(
        query="q",
        tools=[{"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    # One execution, no second tool round: round 1 + synthesis = 2 API calls.
    assert tool_manager.execute_tool.call_count == 1
    assert client.messages.create.call_count == 2
    synth_kwargs = client.messages.create.call_args_list[1].kwargs
    assert "tools" not in synth_kwargs
    # The failure string is fed back so Claude can explain it.
    assert "failed: boom" in str(synth_kwargs["messages"])
    assert answer == "Sorry, that search failed."


@patch("ai_generator.anthropic.Anthropic")
def test_unknown_tool_terminates_gracefully(mock_anthropic_cls):
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [tool_use_block("nope", {"query": "x"}, block_id="r1")],
            stop_reason="tool_use",
        ),
        make_response(
            [text_block("That tool is unavailable.")], stop_reason="end_turn"
        ),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.return_value = "Tool 'nope' not found"

    answer = gen.generate_response(
        query="q",
        tools=[{"name": "nope"}],
        tool_manager=tool_manager,
    )

    assert tool_manager.execute_tool.call_count == 1
    assert client.messages.create.call_count == 2
    assert "tools" not in client.messages.create.call_args_list[1].kwargs
    assert answer == "That tool is unavailable."


# --------------------------------------------------------------------------- #
# Context accumulation + safety
# --------------------------------------------------------------------------- #


@patch("ai_generator.anthropic.Anthropic")
def test_message_accumulation_order(mock_anthropic_cls):
    """The synthesis call carries the full transcript with matched tool ids."""
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.side_effect = [
        make_response(
            [
                tool_use_block(
                    "get_course_outline", {"course_title": "MCP"}, block_id="r1"
                )
            ],
            stop_reason="tool_use",
        ),
        make_response(
            [tool_use_block("search_course_content", {"query": "x"}, block_id="r2")],
            stop_reason="tool_use",
        ),
        make_response([text_block("done")], stop_reason="end_turn"),
    ]
    tool_manager = MagicMock()
    tool_manager.execute_tool.side_effect = ["R1", "R2"]

    gen.generate_response(
        query="q",
        tools=[{"name": "get_course_outline"}, {"name": "search_course_content"}],
        tool_manager=tool_manager,
    )

    messages = client.messages.create.call_args_list[2].kwargs["messages"]
    assert [m["role"] for m in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
        "user",
    ]
    # Each tool_result references the tool_use id from the preceding assistant turn.
    assert messages[2]["content"][0]["tool_use_id"] == "r1"
    assert messages[2]["content"][0]["content"] == "R1"
    assert messages[4]["content"][0]["tool_use_id"] == "r2"
    assert messages[4]["content"][0]["content"] == "R2"


@patch("ai_generator.anthropic.Anthropic")
def test_returns_safe_text_when_content_empty(mock_anthropic_cls):
    """An empty content list must not crash with IndexError -> HTTP 500."""
    gen, client = _make_generator(mock_anthropic_cls)
    client.messages.create.return_value = make_response([], stop_reason="end_turn")

    answer = gen.generate_response(query="anything")

    assert isinstance(answer, str)  # a graceful fallback string, not a crash
