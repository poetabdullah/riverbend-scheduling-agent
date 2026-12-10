"""Model access behind a small interface, so tests script it and CI never calls a real one."""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_REPLY_TOKENS = 600
# Models known to accept the thinking and effort options. Any other model (Haiku rejects them with
# a 400) is sent neither, so RIVERBEND_MODEL can name any model.
THINKING_MODELS = ("claude-sonnet-5-5",)


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass(frozen=True)
class ModelReply:
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage = field(default_factory=Usage)

    def content_blocks(self) -> list[dict[str, Any]]:
        """This reply as the assistant message content that goes back into the history."""
        blocks: list[dict[str, Any]] = []
        if self.text:
            blocks.append({"type": "text", "text": self.text})
        blocks += [
            {"type": "tool_use", "id": c.id, "name": c.name, "input": c.input}
            for c in self.tool_calls
        ]
        return blocks


@dataclass(frozen=True)
class ModelFailure:
    """Why a model call failed, safe to log and print: no key, no prompt, no patient text."""

    error_class: str
    status: int | None
    error_type: str | None
    message: str
    request_id: str | None

    def describe(self) -> str:
        return (
            f"{self.error_class} status={self.status} type={self.error_type} "
            f"request_id={self.request_id}: {self.message}"
        )


ACCOUNT_STATUSES = (401, 402, 403)


def account_problem(failure: ModelFailure) -> str | None:
    """What to fix when a failure is about the account rather than the run, else None.

    Such a failure repeats on every call, so a batch of live runs should stop at the first one.
    """
    if failure.status == 401:
        return (
            "the API key was rejected: replace ANTHROPIC_API_KEY in .env with a valid, complete key"
        )
    if "credit balance" in failure.message.lower() or failure.status == 402:
        return "the account is out of credit: add credits in the Console under Plans & Billing"
    if failure.status == 403:
        return "the key may not use this model: check its workspace and the model access"
    return None


def failure_from(error: Exception) -> ModelFailure:
    """Pull the class, HTTP status, API error type, message and request id out of an SDK error."""
    body = getattr(error, "body", None)
    detail = body.get("error") if isinstance(body, dict) else None
    error_type = detail.get("type") if isinstance(detail, dict) else None
    message = getattr(error, "message", None) or str(error)
    return ModelFailure(
        type(error).__name__,
        getattr(error, "status_code", None),
        error_type if isinstance(error_type, str) else None,
        " ".join(str(message).split())[:500],
        getattr(error, "request_id", None),
    )


class ModelError(Exception):
    """The model could not be reached or refused the request."""

    def __init__(self, message: str, failure: ModelFailure | None = None) -> None:
        super().__init__(message)
        self.failure = failure or ModelFailure("ModelError", None, None, message, None)


class Model(Protocol):
    def complete(
        self,
        *,
        system: str,
        tools: Sequence[dict[str, Any]],
        messages: Sequence[dict[str, Any]],
        allow_tools: bool,
    ) -> ModelReply: ...


class AnthropicModel:
    """Claude through the Anthropic SDK. The system prompt and the tool list are static and carry
    the cache breakpoints; the per-turn state summary is the last message (A-20)."""

    def __init__(self, client: anthropic.Anthropic, model: str = DEFAULT_MODEL) -> None:
        self._client = client
        self._model = model

    def complete(
        self,
        *,
        system: str,
        tools: Sequence[dict[str, Any]],
        messages: Sequence[dict[str, Any]],
        allow_tools: bool,
    ) -> ModelReply:
        cached_tools = copy.deepcopy(list(tools))
        cached_tools[-1]["cache_control"] = {"type": "ephemeral"}
        request: dict[str, Any] = {
            "model": self._model,
            "max_tokens": MAX_REPLY_TOKENS,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "tools": cached_tools,
            "messages": list(messages),
            # No sampling parameters: this model family rejects non-default values. Speed and
            # consistency come from strict schemas, low effort and no extended thinking.
        }
        if self._model.startswith(THINKING_MODELS):
            request["thinking"] = {"type": "between_tools"}
            request["output_config"] = {"effort": "low"}
        if not allow_tools:
            request["tool_choice"] = {"type": "none"}
        try:
            response = self._client.messages.create(**request)
        except anthropic.APIError as error:
            failure = failure_from(error)
            raise ModelError(f"The model request failed: {failure.describe()}", failure) from error
        if response.stop_reason == "refusal":
            raise ModelError("The model declined to answer.")
        text = "".join(block.text for block in response.content if block.type == "text")
        calls = tuple(
            ToolCall(block.id, block.name, dict(block.input))
            for block in response.content
            if block.type == "tool_use"
        )
        usage = response.usage
        return ModelReply(
            text.strip(),
            calls,
            Usage(
                usage.input_tokens,
                usage.output_tokens,
                usage.cache_read_input_tokens or 0,
                usage.cache_creation_input_tokens or 0,
            ),
        )


def say(text: str) -> ModelReply:
    """A scripted reply that only speaks."""
    return ModelReply(text=text)


def call(tool: str, /, *, said: str = "", **arguments: Any) -> ModelReply:
    """A scripted reply that calls one tool (optionally speaking first). The tool's arguments
    are keywords, so a tool argument may itself be called `name`."""
    return ModelReply(text=said, tool_calls=(ToolCall(f"toolu_{tool}", tool, arguments),))


@dataclass
class ScriptedModel:
    """Replays a fixed list of replies and records every request it receives (R-72)."""

    script: list[ModelReply | Callable[[list[dict[str, Any]]], ModelReply]]
    requests: list[dict[str, Any]] = field(default_factory=list)

    def complete(
        self,
        *,
        system: str,
        tools: Sequence[dict[str, Any]],
        messages: Sequence[dict[str, Any]],
        allow_tools: bool,
    ) -> ModelReply:
        bad = [m["role"] for m in messages if m["role"] not in ("user", "assistant")]
        if bad:
            raise AssertionError(
                f"the Messages API accepts only user and assistant roles, got {bad}"
            )
        self.requests.append(
            {
                "system": system,
                "tools": list(tools),
                "messages": copy.deepcopy(list(messages)),
                "allow_tools": allow_tools,
            }
        )
        if not self.script:
            raise AssertionError("the scripted model ran out of replies")
        step = self.script.pop(0)
        return step(list(messages)) if callable(step) else step
