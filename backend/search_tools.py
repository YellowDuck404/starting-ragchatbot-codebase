import json
from typing import Dict, Any, Optional, Protocol
from abc import ABC, abstractmethod
from vector_store import VectorStore, SearchResults


class Tool(ABC):
    """Abstract base class for all tools"""
    
    @abstractmethod
    def get_tool_definition(self) -> Dict[str, Any]:
        """Return Anthropic tool definition for this tool"""
        pass
    
    @abstractmethod
    def execute(self, **kwargs) -> str:
        """Execute the tool with given parameters"""
        pass


class CourseSearchTool(Tool):
    """Tool for searching course content with semantic course name matching"""
    
    def __init__(self, vector_store: VectorStore):
        self.store = vector_store
        self.last_sources = []  # Track sources from last search
    
    def get_tool_definition(self) -> Dict[str, Any]:
        """Return Anthropic tool definition for this tool"""
        return {
            "name": "search_course_content",
            "description": "Search course materials with smart course name matching and lesson filtering",
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string", 
                        "description": "What to search for in the course content"
                    },
                    "course_name": {
                        "type": "string",
                        "description": "Course title (partial matches work, e.g. 'MCP', 'Introduction')"
                    },
                    "lesson_number": {
                        "type": "integer",
                        "description": "Specific lesson number to search within (e.g. 1, 2, 3)"
                    }
                },
                "required": ["query"]
            }
        }
    
    def execute(self, query: str, course_name: Optional[str] = None, lesson_number: Optional[int] = None) -> str:
        """
        Execute the search tool with given parameters.
        
        Args:
            query: What to search for
            course_name: Optional course filter
            lesson_number: Optional lesson filter
            
        Returns:
            Formatted search results or error message
        """
        
        # Use the vector store's unified search interface
        results = self.store.search(
            query=query,
            course_name=course_name,
            lesson_number=lesson_number
        )
        
        # Handle errors
        if results.error:
            return results.error
        
        # Handle empty results
        if results.is_empty():
            filter_info = ""
            if course_name:
                filter_info += f" in course '{course_name}'"
            if lesson_number:
                filter_info += f" in lesson {lesson_number}"
            return f"No relevant content found{filter_info}."
        
        # Format and return results
        return self._format_results(results)
    
    def _format_results(self, results: SearchResults) -> str:
        """Format search results with course and lesson context"""
        formatted = []
        sources = []  # Track sources for the UI

        for doc, meta in zip(results.documents, results.metadata):
            course_title = meta.get('course_title', 'unknown')
            lesson_num = meta.get('lesson_number')

            # Build context header
            header = f"[{course_title}"
            if lesson_num is not None:
                header += f" - Lesson {lesson_num}"
            header += "]"

            # Build the display label for the source
            source_text = course_title
            if lesson_num is not None:
                source_text += f" - Lesson {lesson_num}"

            # Look up the lesson video link so the UI can make the source clickable
            # (None when the chunk has no lesson number or no stored link)
            lesson_link = None
            if lesson_num is not None:
                lesson_link = self.store.get_lesson_link(course_title, lesson_num)

            sources.append({"text": source_text, "link": lesson_link})

            formatted.append(f"{header}\n{doc}")
        
        # Store sources for retrieval
        self.last_sources = sources
        
        return "\n\n".join(formatted)

class CourseOutlineTool(Tool):
    """Tool for returning a course outline: title, course link, and full lesson list"""

    def __init__(self, vector_store: VectorStore):
        self.store = vector_store
        self.last_sources = []  # Track sources from last outline lookup

    def get_tool_definition(self) -> Dict[str, Any]:
        """Return Anthropic tool definition for this tool"""
        return {
            "name": "get_course_outline",
            "description": (
                "Get the outline of a course: its title, course link, and the full "
                "list of lessons (each lesson's number and title). Use this for "
                "questions about a course's structure, syllabus, or which lessons it contains."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "course_title": {
                        "type": "string",
                        "description": "Course title (partial matches work, e.g. 'MCP', 'Introduction')"
                    }
                },
                "required": ["course_title"]
            }
        }

    def execute(self, course_title: str) -> str:
        """
        Return the outline of a course from the course metadata collection.

        Args:
            course_title: Course title to look up (partial matches are resolved)

        Returns:
            Formatted outline (title, link, lessons) or an error message
        """
        # Resolve the (possibly partial) title to the exact stored course title
        resolved_title = self.store._resolve_course_name(course_title)
        if not resolved_title:
            return f"No course found matching '{course_title}'."

        # Read the course metadata from the course_catalog collection
        results = self.store.course_catalog.get(ids=[resolved_title])
        if not results or not results.get('metadatas'):
            return f"No metadata found for course '{resolved_title}'."

        metadata = results['metadatas'][0]
        course_link = metadata.get('course_link')
        lessons_json = metadata.get('lessons_json')
        lessons = json.loads(lessons_json) if lessons_json else []

        # Order lessons by number for a stable, readable outline
        lessons = sorted(lessons, key=lambda lesson: lesson.get('lesson_number', 0))

        # Build the outline text
        lines = [f"Course Title: {resolved_title}"]
        if course_link:
            lines.append(f"Course Link: {course_link}")
        lines.append(f"Lessons ({len(lessons)}):")
        for lesson in lessons:
            lesson_num = lesson.get('lesson_number')
            lesson_title = lesson.get('lesson_title', 'Untitled')
            lines.append(f"  Lesson {lesson_num}: {lesson_title}")

        # Track the course as the UI source (linking to the course page when available)
        self.last_sources = [{"text": resolved_title, "link": course_link}]

        return "\n".join(lines)


class ToolManager:
    """Manages available tools for the AI"""
    
    def __init__(self):
        self.tools = {}
        # Sources collected across every tool execution in the current query, in
        # execution order. Accumulating here (rather than reading each tool's
        # last_sources at the end) keeps sources correct across multiple rounds
        # and when the same tool runs more than once.
        self.collected_sources = []

    def register_tool(self, tool: Tool):
        """Register any tool that implements the Tool interface"""
        tool_def = tool.get_tool_definition()
        tool_name = tool_def.get("name")
        if not tool_name:
            raise ValueError("Tool must have a 'name' in its definition")
        self.tools[tool_name] = tool

    
    def get_tool_definitions(self) -> list:
        """Get all tool definitions for Anthropic tool calling"""
        return [tool.get_tool_definition() for tool in self.tools.values()]
    
    def execute_tool(self, tool_name: str, **kwargs) -> str:
        """Execute a tool by name with given parameters"""
        if tool_name not in self.tools:
            return f"Tool '{tool_name}' not found"

        tool = self.tools[tool_name]

        # Clear this tool's sources before running so we only capture the sources
        # from THIS execution (never stale sources from an earlier round or from a
        # branch that returned an error without updating last_sources).
        if hasattr(tool, "last_sources"):
            tool.last_sources = []

        # Degrade a tool failure to a string result the model can narrate,
        # rather than letting it propagate to app.py and become an HTTP 500.
        try:
            result = tool.execute(**kwargs)
        except Exception as e:
            return f"Tool '{tool_name}' failed: {e}"

        # Accumulate this execution's sources in order, de-duped so a lesson that
        # appears in more than one round is not shown twice.
        for source in getattr(tool, "last_sources", None) or []:
            if source not in self.collected_sources:
                self.collected_sources.append(source)

        return result

    def get_last_sources(self) -> list:
        """Get the sources collected across all tool executions this query."""
        return self.collected_sources

    def reset_sources(self):
        """Reset collected sources and each source-tracking tool's last_sources."""
        self.collected_sources = []
        for tool in self.tools.values():
            if hasattr(tool, 'last_sources'):
                tool.last_sources = []