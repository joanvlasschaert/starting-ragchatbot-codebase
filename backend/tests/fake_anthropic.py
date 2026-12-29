"""An offline stand-in for the Anthropic Messages API.

It plugs in below the real SDK (as an HTTP transport), so requests are built and
responses parsed exactly as in production, but nothing reaches the network. It
enforces the documented API rules that matter to this app, which a plain
MagicMock would silently accept:

- retired models return 404
  https://platform.claude.com/docs/en/about-claude/model-deprecations
- current models reject non-default sampling parameters, and may put a thinking
  block before the text
  https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide
- a thinking block sent back after `system`, `tools` or an earlier message
  changed is rejected
  https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks
"""

import json

import anthropic
import httpx

# From the model deprecations page, checked 2026-12-29
RETIRED_MODELS = {
    "claude-3-haiku-20240307",
    "claude-3-5-haiku-20241022",
    "claude-3-7-sonnet-20250219",
    "claude-sonnet-4-20250514",
    "claude-opus-4-20250514",
    "claude-opus-4-1-20250805",
    "claude-sonnet-4-5",
    "claude-sonnet-4-5-20250929",
}

# Models that run every check below
CURRENT_MODELS = {"claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"}


class FakeAnthropicAPI:
    """Requests the tools in `tool_rounds`, one round per reply, then answers in text.

    Each round is a list of (tool name, input). As in the real API, no tool is
    requested when the request has no tools or sets tool_choice to none.
    """

    def __init__(
        self,
        tool_rounds=(),
        answer="Final answer.",
        thinking=None,
        reject_sampling=None,
    ):
        self.tool_rounds = tool_rounds
        self.answer = answer  # None means no text block at all
        # None: decide from the requested model
        self._thinking = thinking
        self._reject_sampling = reject_sampling
        self.requests = []
        self._prefixes = {}  # thinking signature -> what preceded the block

    def client(self):
        """A real SDK client that talks to this fake"""
        return anthropic.Anthropic(
            api_key="test-key",
            base_url="https://fake.invalid",
            max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(self._handle)),
        )

    def _handle(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        model = body["model"]
        current = model in CURRENT_MODELS
        thinking = current if self._thinking is None else self._thinking
        reject_sampling = (
            current if self._reject_sampling is None else self._reject_sampling
        )

        if model in RETIRED_MODELS:
            return self._error(404, "not_found_error", f"model: {model}")
        if reject_sampling and body.get("temperature", 1) != 1:
            return self._error(
                400,
                "invalid_request_error",
                "`temperature` is not supported for this model",
            )
        for index, message in enumerate(body["messages"]):
            if not isinstance(message["content"], list):
                continue
            for block in message["content"]:
                if block["type"] == "thinking" and self._prefixes.get(
                    block["signature"]
                ) != self._prefix(body, index):
                    return self._error(
                        400,
                        "invalid_request_error",
                        "The block is bound to a different conversation.",
                    )

        content = []
        if thinking:
            signature = f"sig_{len(self.requests)}"
            self._prefixes[signature] = self._prefix(body, len(body["messages"]))
            content.append({"type": "thinking", "thinking": "", "signature": signature})

        can_call = (
            body.get("tools") and body.get("tool_choice", {}).get("type") != "none"
        )
        rounds_done = sum(m["role"] == "assistant" for m in body["messages"])
        if can_call and rounds_done < len(self.tool_rounds):
            for index, (name, tool_input) in enumerate(self.tool_rounds[rounds_done]):
                content.append(
                    {
                        "type": "tool_use",
                        "id": f"toolu_{rounds_done}_{index}",
                        "name": name,
                        "input": tool_input,
                    }
                )
            return self._message(model, content, "tool_use")

        if self.answer is None:
            return self._message(model, content, "max_tokens")
        content.append({"type": "text", "text": self.answer})
        return self._message(model, content, "end_turn")

    @staticmethod
    def _prefix(body, message_count):
        """What the API compares: system, tools and the messages before a block"""
        return json.dumps(
            [body.get("system"), body.get("tools"), body["messages"][:message_count]],
            sort_keys=True,
        )

    @staticmethod
    def _message(model, content, stop_reason):
        return httpx.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": content,
                "stop_reason": stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    @staticmethod
    def _error(status, kind, message):
        return httpx.Response(
            status, json={"type": "error", "error": {"type": kind, "message": message}}
        )
