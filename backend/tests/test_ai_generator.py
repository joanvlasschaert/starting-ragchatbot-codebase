"""AIGenerator: does it call CourseSearchTool correctly and return the answer?

The first group uses a lenient fake API to test the tool-calling logic alone.
The second checks one documented rule of current models at a time.
"""

import pytest

from ai_generator import AIGenerator
from fake_anthropic import FakeAnthropicAPI
from search_tools import CourseSearchTool, ToolManager

SEARCH = (
    "search_course_content",
    {"query": "feathers", "course_name": "Penguin", "lesson_number": 1},
)
SEARCH_AGAIN = ("search_course_content", {"query": "plumage"})
BROKEN = ("search_course_content", {"query": "broken"})


class SpySearchTool(CourseSearchTool):
    """Records its calls, and fails when the query is 'broken'"""

    def __init__(self):
        super().__init__(vector_store=None)
        self.calls = []

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["query"] == "broken":
            raise RuntimeError("secret database details")
        return f"Result for {kwargs['query']}"


def ask(api, model="lenient-test-model", **kwargs):
    generator = AIGenerator("test-key", model)
    generator.client = api.client()
    tool, manager = SpySearchTool(), ToolManager()
    manager.register_tool(tool)
    answer = generator.generate_response(
        "What are feathers for?",
        tools=manager.get_tool_definitions(),
        tool_manager=manager,
        **kwargs,
    )
    return answer, tool


def tool_choices(api):
    return [request["tool_choice"]["type"] for request in api.requests]


def tool_results(request):
    """The results in the last message of a request, as (id, text, is_error)"""
    return [
        (r["tool_use_id"], r["content"], r.get("is_error", False))
        for r in request["messages"][-1]["content"]
    ]


def test_offers_the_search_tool_to_claude():
    api = FakeAnthropicAPI()
    ask(api)
    assert [t["name"] for t in api.requests[0]["tools"]] == ["search_course_content"]


def test_does_not_search_when_claude_answers_directly():
    api = FakeAnthropicAPI()
    answer, tool = ask(api)
    assert (answer, tool.calls, tool_choices(api)) == ("Final answer.", [], ["auto"])


def test_one_round():
    api = FakeAnthropicAPI([[SEARCH]])
    answer, tool = ask(api)
    assert answer == "Final answer."
    assert tool.calls == [SEARCH[1]]
    # Claude could have searched again after seeing the first result
    assert tool_choices(api) == ["auto", "auto"]
    assert tool_results(api.requests[1]) == [
        ("toolu_0_0", "Result for feathers", False)
    ]


def test_two_rounds():
    api = FakeAnthropicAPI([[SEARCH], [SEARCH_AGAIN]])
    answer, tool = ask(api)
    assert answer == "Final answer."
    assert tool.calls == [SEARCH[1], SEARCH_AGAIN[1]]
    assert tool_choices(api) == ["auto", "auto", "none"]
    # The last request holds the whole conversation, including the first result
    roles = [m["role"] for m in api.requests[2]["messages"]]
    assert roles == ["user", "assistant", "user", "assistant", "user"]
    assert api.requests[2]["messages"][:3] == api.requests[1]["messages"]
    assert tool_results(api.requests[2]) == [("toolu_1_0", "Result for plumage", False)]


def test_no_third_round():
    api = FakeAnthropicAPI([[SEARCH], [SEARCH_AGAIN], [SEARCH]])
    answer, tool = ask(api)
    assert answer == "Final answer."
    assert len(tool.calls) == 2
    assert len(api.requests) == 3


def test_failure_in_round_one_stops_searching():
    api = FakeAnthropicAPI([[BROKEN], [SEARCH]])
    answer, tool = ask(api)
    assert answer == "Final answer."
    assert tool.calls == [BROKEN[1]]
    assert tool_choices(api) == ["auto", "none"]
    [(_, text, is_error)] = tool_results(api.requests[1])
    assert is_error and text
    assert "secret" not in text


def test_failure_in_round_two_keeps_the_first_result():
    api = FakeAnthropicAPI([[SEARCH], [BROKEN]])
    answer, _ = ask(api)
    assert answer == "Final answer."
    assert tool_choices(api) == ["auto", "auto", "none"]
    assert "Result for feathers" in str(api.requests[2]["messages"])
    assert tool_results(api.requests[2])[0][2]


def test_parallel_calls_are_one_round_and_all_get_a_result():
    api = FakeAnthropicAPI([[BROKEN, SEARCH]])
    answer, tool = ask(api)
    assert answer == "Final answer."
    assert tool.calls == [BROKEN[1], SEARCH[1]]
    assert tool_choices(api) == ["auto", "none"]
    failed, succeeded = tool_results(api.requests[1])
    assert (failed[0], failed[2]) == ("toolu_0_0", True)
    assert succeeded == ("toolu_0_1", "Result for feathers", False)


def test_tools_and_system_never_change_between_requests():
    api = FakeAnthropicAPI([[SEARCH], [SEARCH_AGAIN]])
    ask(api, conversation_history="User: hello")
    first = api.requests[0]
    assert "User: hello" in first["system"]
    for request in api.requests[1:]:
        assert (request["system"], request["tools"]) == (
            first["system"],
            first["tools"],
        )


# Rules of current models, one at a time


def test_sends_no_sampling_parameters():
    api = FakeAnthropicAPI(reject_sampling=True)
    assert ask(api)[0] == "Final answer."


def test_direct_answer_after_a_thinking_block():
    assert ask(FakeAnthropicAPI(thinking=True))[0] == "Final answer."


def test_search_answer_when_claude_thinks_first():
    """Sending the thinking block back requires an unchanged tools list"""
    assert (
        ask(FakeAnthropicAPI([[SEARCH], [SEARCH_AGAIN]], thinking=True))[0]
        == "Final answer."
    )


def test_response_without_text_does_not_crash():
    """Thinking can use up max_tokens before any text is written"""
    answer, _ = ask(FakeAnthropicAPI(thinking=True, answer=None))
    assert isinstance(answer, str) and answer


@pytest.mark.parametrize(
    "model", ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]
)
def test_search_works_on_current_models(model):
    answer, tool = ask(FakeAnthropicAPI([[SEARCH], [SEARCH_AGAIN]]), model=model)
    assert answer == "Final answer."
    assert len(tool.calls) == 2
