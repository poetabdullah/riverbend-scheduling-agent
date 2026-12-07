"""The model adapter and the scripted stand-in (R-72, R-135, R-136)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from riverbend.agent.model import (
    DEFAULT_MODEL,
    AnthropicModel,
    ModelError,
    ModelReply,
    ScriptedModel,
    ToolCall,
    Usage,
    call,
    say,
)
from riverbend.cli import model_name

TOOLS = [
    {"name": "a", "input_schema": {"type": "object"}},
    {"name": "b", "input_schema": {"type": "object"}},
]


class FakeMessages:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response, self.error = response, error
        self.requests: list[dict[str, Any]] = []

    def create(self, **request: Any) -> Any:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.response


def reply(blocks: list[Any], stop: str = "end_turn") -> Any:
    usage = SimpleNamespace(
        input_tokens=120,
        output_tokens=15,
        cache_read_input_tokens=100,
        cache_creation_input_tokens=None,
    )
    return SimpleNamespace(content=blocks, stop_reason=stop, usage=usage)


def model_with(fake: FakeMessages) -> AnthropicModel:
    return AnthropicModel(SimpleNamespace(messages=fake), "claude-sonnet-5-5")  # type: ignore[arg-type]  # a fake client


def test_the_request_has_no_sampling_parameters_and_the_cache_breakpoints() -> None:
    fake = FakeMessages(reply([SimpleNamespace(type="text", text=" Hello. ")]))
    result = model_with(fake).complete(
        system="rules", tools=TOOLS, messages=[{"role": "user", "content": "hi"}], allow_tools=True
    )
    request = fake.requests[0]
    assert not {"temperature", "top_p", "top_k"} & set(request)  # rejected by this model family
    assert request["model"] == "claude-sonnet-5-5"
    assert request["thinking"] == {"type": "between_tools"}
    assert request["output_config"] == {"effort": "low"}
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in request["tools"][0]
    assert request["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in TOOLS[-1]  # the caller's list is not modified
    assert "tool_choice" not in request
    assert result.text == "Hello."
    assert result.usage == Usage(120, 15, 100, 0)


def test_tools_can_be_switched_off_for_the_final_answer() -> None:
    fake = FakeMessages(reply([SimpleNamespace(type="text", text="done")]))
    model_with(fake).complete(system="s", tools=TOOLS, messages=[], allow_tools=False)
    assert fake.requests[0]["tool_choice"] == {"type": "none"}


def test_tool_calls_are_parsed_with_their_arguments() -> None:
    block = SimpleNamespace(type="tool_use", id="toolu_1", name="a", input={"x": 1})
    result = model_with(FakeMessages(reply([block]))).complete(
        system="s", tools=TOOLS, messages=[], allow_tools=True
    )
    assert result.tool_calls == (ToolCall("toolu_1", "a", {"x": 1}),)
    assert result.content_blocks() == [
        {"type": "tool_use", "id": "toolu_1", "name": "a", "input": {"x": 1}}
    ]


def test_a_refusal_and_an_api_failure_become_model_errors() -> None:
    refusing = model_with(FakeMessages(reply([], stop="refusal")))
    with pytest.raises(ModelError, match="declined"):
        refusing.complete(system="s", tools=TOOLS, messages=[], allow_tools=True)
    down = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
    failing = model_with(FakeMessages(error=down))
    with pytest.raises(ModelError, match="failed"):
        failing.complete(system="s", tools=TOOLS, messages=[], allow_tools=True)


def test_model_id_resolution_prefers_the_flag_then_the_environment_then_the_default() -> None:
    assert model_name("flag-model", {"RIVERBEND_MODEL": "env-model"}) == "flag-model"
    assert model_name(None, {"RIVERBEND_MODEL": "env-model"}) == "env-model"
    assert model_name(None, {}) == DEFAULT_MODEL == "claude-sonnet-5-5"


def test_the_scripted_model_rejects_roles_the_api_would_reject() -> None:
    model = ScriptedModel([say("ok")])
    with pytest.raises(AssertionError, match="only user and assistant"):
        model.complete(
            system="s", tools=[], messages=[{"role": "system", "content": "x"}], allow_tools=True
        )


def test_scripted_helpers_build_replies() -> None:
    assert say("hi") == ModelReply(text="hi")
    scripted = call("check_insurance", said="One moment.", plan="Aetna")
    assert scripted.text == "One moment."
    assert scripted.tool_calls[0].input == {"plan": "Aetna"}
    model = ScriptedModel([lambda messages: say(str(len(messages)))])
    assert model.complete(system="s", tools=[], messages=[], allow_tools=True).text == "0"
    with pytest.raises(AssertionError, match="ran out"):
        model.complete(system="s", tools=[], messages=[], allow_tools=True)
