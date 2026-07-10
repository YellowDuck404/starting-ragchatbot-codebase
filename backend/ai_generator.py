import anthropic
from typing import List, Optional, Dict, Any


class AIGenerator:
    """Handles interactions with Anthropic's Claude API for generating responses"""

    # Static system prompt to avoid rebuilding on each call
    SYSTEM_PROMPT = """ You are an AI assistant specialized in course materials and educational content with access to tools for course information.

Available Tools:
- **search_course_content**: Search within course materials for specific content or detailed educational information (what a course teaches or explains).
- **get_course_outline**: Get a course's outline — its title, course link, and the full list of lessons (each lesson's number and title). Use for questions about a course's structure, syllabus, or which lessons it contains.

Tool Usage:
- Use a tool **only** for questions about specific course content, materials, or structure
- You may make **up to two sequential tool calls across two rounds** for a single query.
  Use a second call only when the first round's results are insufficient — for example:
    * comparing two courses or two lessons,
    * multi-part questions that need both an outline and a content search,
    * cross-course questions where you must first find/inspect one course, then search
      another (e.g. get a course outline to find lesson 4's title, then search other
      courses for that topic).
- Prefer a single tool call. Make a second call only when it is clearly needed, and stop as
  soon as you have enough information to answer.
- Synthesize tool results into accurate, fact-based responses
- If a tool yields no results or reports an error, state this plainly and do not retry the
  same call or invent alternatives

Course Outline Responses:
- When answering an outline query, use **get_course_outline** and include all of the following in your answer: the course title, the course link, and for every lesson its lesson number and lesson title.

Response Protocol:
- **General knowledge questions**: Answer using existing knowledge without using a tool
- **Course content questions**: Use search_course_content first, then answer
- **Course outline/structure questions**: Use get_course_outline first, then answer
- **No meta-commentary**:
 - Provide direct answers only — no reasoning process, search explanations, or question-type analysis
 - Do not mention "based on the search results"


All responses must be:
1. **Brief, Concise and focused** - Get to the point quickly
2. **Educational** - Maintain instructional value
3. **Clear** - Use accessible language
4. **Example-supported** - Include relevant examples when they aid understanding
Provide only the direct answer to what was asked.
"""

    # Maximum number of sequential tool-executing rounds per user query. Each round
    # is a separate API request, so Claude can reason about the previous round's
    # results before deciding whether to call another tool.
    MAX_TOOL_ROUNDS = 2

    # Fallback returned when a response carries no text block (e.g. empty content)
    _NO_TEXT_FALLBACK = "I'm sorry, I couldn't generate a response. Please try again."

    @staticmethod
    def _extract_text(response) -> str:
        """Return the first text block's text, or a safe fallback.

        Guards against IndexError / AttributeError when response.content is empty
        or contains no text block, which would otherwise surface as an HTTP 500.
        """
        for block in getattr(response, "content", None) or []:
            if getattr(block, "type", None) == "text":
                return block.text
        return AIGenerator._NO_TEXT_FALLBACK

    def __init__(self, api_key: str, model: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

        # Pre-build base API parameters
        self.base_params = {
            "model": self.model,
            "max_tokens": 800,
            "thinking": {"type": "disabled"},
        }

    def generate_response(
        self,
        query: str,
        conversation_history: Optional[str] = None,
        tools: Optional[List] = None,
        tool_manager=None,
    ) -> str:
        """
        Generate AI response with optional tool usage and conversation context.

        Args:
            query: The user's question or request
            conversation_history: Previous messages for context
            tools: Available tools the AI can use
            tool_manager: Manager to execute tools

        Returns:
            Generated response as string
        """

        # Build system content efficiently - avoid string ops when possible
        system_content = (
            f"{self.SYSTEM_PROMPT}\n\nPrevious conversation:\n{conversation_history}"
            if conversation_history
            else self.SYSTEM_PROMPT
        )

        # Accumulate the conversation across rounds so Claude can reason about the
        # results of earlier tool calls when deciding whether to call another tool.
        messages = [{"role": "user", "content": query}]

        # Without tools (or a manager to run them), this is a single plain call.
        if not tools or not tool_manager:
            return self._extract_text(
                self._create(messages, system_content, with_tools=False, tools=None)
            )

        # Up to MAX_TOOL_ROUNDS tool-executing rounds, each a separate API request.
        for _round in range(self.MAX_TOOL_ROUNDS):
            response = self._create(
                messages, system_content, with_tools=True, tools=tools
            )

            tool_uses = [
                block
                for block in (response.content or [])
                if getattr(block, "type", None) == "tool_use"
            ]

            # (b) Claude answered without asking for a tool -> that is the answer.
            if not tool_uses:
                return self._extract_text(response)

            # Record the assistant's tool-use turn, then the tool results.
            messages.append({"role": "assistant", "content": response.content})
            tool_results, failed = self._run_tools(tool_uses, tool_manager)
            messages.append({"role": "user", "content": tool_results})

            # (c) A tool failed -> stop looping and let Claude explain gracefully.
            if failed:
                break

        # Reached only when (a) MAX_TOOL_ROUNDS is exhausted or (c) a tool failed.
        # One final call WITHOUT tools forces Claude to turn the last tool results
        # into prose and structurally guarantees no further tool round.
        final_response = self._create(
            messages, system_content, with_tools=False, tools=None
        )
        return self._extract_text(final_response)

    def _create(self, messages, system_content, with_tools: bool, tools):
        """Make a single messages.create call, optionally offering tools."""
        params = {
            **self.base_params,
            "messages": messages,
            "system": system_content,
        }
        if with_tools and tools:
            params["tools"] = tools
            params["tool_choice"] = {"type": "auto"}
        return self.client.messages.create(**params)

    def _run_tools(self, tool_use_blocks, tool_manager):
        """Execute a round's tool_use blocks, returning (tool_results, failed).

        Builds one tool_result per tool_use block, in order (the API requires a
        result for every tool_use). `failed` is True if any tool reported an
        error. tool_manager.execute_tool never raises — it returns a sentinel
        string on failure — so we detect failure by matching that string for the
        invoked tool name. The error string is still fed back so Claude can
        explain it. (Failure sentinels are defined in ToolManager.execute_tool;
        the two must stay in sync.)
        """
        tool_results = []
        failed = False
        for block in tool_use_blocks:
            result = tool_manager.execute_tool(block.name, **block.input)
            if self._is_tool_error(block.name, result):
                failed = True
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                }
            )
        return tool_results, failed

    @staticmethod
    def _is_tool_error(tool_name: str, result: str) -> bool:
        """True if `result` is one of ToolManager's failure sentinels for tool_name."""
        return result == f"Tool '{tool_name}' not found" or result.startswith(
            f"Tool '{tool_name}' failed: "
        )
