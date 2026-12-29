import anthropic
from typing import List, Optional, Dict, Any, Tuple

class AIGenerator:
    """Handles interactions with Anthropic's Claude API for generating responses"""
    
    # Tool rounds per question. Each is one API request, plus one for the final answer.
    MAX_TOOL_ROUNDS = 2
    
    # Static system prompt to avoid rebuilding on each call
    SYSTEM_PROMPT = """ You are an AI assistant specialized in course materials and educational content with access to tools for course information.

Tool Usage:
- `search_course_content`: use **only** for questions about specific course content or detailed educational materials
- `get_course_outline`: use for questions about a course's outline, structure, link, or list of lessons
- **Two rounds of tool use per question maximum.** Use the second only when the first result isn't enough to answer, such as when you need one result to decide what to look up next, or when a search found nothing and different wording may help
- Example: for "Which other course covers the topic of lesson 4 in course X?", get the outline of course X to find the topic, then search for that topic without a course filter
- Synthesize tool results into accurate, fact-based responses
- If the tools yield no useful results, state this clearly without offering alternatives
- If a tool fails, answer with the information you have and say briefly what you couldn't look up

Response Protocol:
- **General knowledge questions**: Answer using existing knowledge without using tools
- **Course-specific questions**: Search first, then answer
- **Questions asking for an outline or list of lessons**: Get the outline first, then always return the course title, the course link, and the number and title of every lesson. List all lessons, one per line, without omitting or summarizing any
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
    
    def __init__(self, api_key: str, model: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        
        # Pre-build base API parameters
        self.base_params = {
            "model": self.model,
            "max_tokens": 16000  # Includes thinking, not just the answer
        }
    
    def generate_response(self, query: str,
                         conversation_history: Optional[str] = None,
                         tools: Optional[List] = None,
                         tool_manager=None) -> str:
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
        
        # Prepare API call parameters efficiently
        api_params = {
            **self.base_params,
            "messages": [{"role": "user", "content": query}],
            "system": system_content
        }
        
        # Add tools if available
        if tools:
            api_params["tools"] = tools
            api_params["tool_choice"] = {"type": "auto"}
        
        for _ in range(self.MAX_TOOL_ROUNDS):
            response = self.client.messages.create(**api_params)
            if response.stop_reason != "tool_use" or not tool_manager:
                return self._get_text(response)
            
            tool_results, failed = self._run_tools(response, tool_manager)
            api_params["messages"] += [
                {"role": "assistant", "content": response.content},
                {"role": "user", "content": tool_results}
            ]
            if failed:
                break
        
        # Make Claude answer with what it has. The tools must stay in the request:
        # the API rejects the thinking blocks sent back if tools or system change.
        api_params["tool_choice"] = {"type": "none"}
        return self._get_text(self.client.messages.create(**api_params))
    
    def _run_tools(self, response, tool_manager) -> Tuple[List[Dict[str, Any]], bool]:
        """
        Run every tool call in a response.
        
        Args:
            response: The response containing tool use requests
            tool_manager: Manager to execute tools
            
        Returns:
            Tuple of (one result per tool call, whether any tool failed)
        """
        results = []
        failed = False
        for block in response.content:
            if block.type != "tool_use":
                continue
            result = {"type": "tool_result", "tool_use_id": block.id}
            try:
                result["content"] = tool_manager.execute_tool(block.name, **block.input)
            except Exception as e:
                print(f"Error running tool {block.name}: {e!r}")
                result["content"] = "The tool failed, so its information is unavailable."
                result["is_error"] = True
                failed = True
            results.append(result)
        return results, failed
    
    @staticmethod
    def _get_text(response) -> str:
        """Join the text blocks, skipping others such as thinking"""
        text = "".join(block.text for block in response.content if block.type == "text")
        return text or "Sorry, I couldn't generate an answer. Please try rephrasing your question."
