"""The model adapter and the scripted stand-in (R-72, R-135, R-136)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from riverbend.agent.factory import model_name
from riverbend.agent.model import (
    DEFAULT_MODEL,
    AnthropicModel,
    ModelError,
    ModelReply,
    ScriptedModel,
    ToolCall,
    Usage,
    call,
    failure_from,
    say,
)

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


@pytest.mark.parametrize("name", ["claude-haiku-5-5", "claude-opus-5-5", "some-future-model"])
def test_a_model_not_known_to_accept_thinking_and_effort_is_sent_neither(name: str) -> None:
    fake = FakeMessages(reply([SimpleNamespace(type="text", text="ok")]))
    model = AnthropicModel(SimpleNamespace(messages=fake), name)  # type: ignore[arg-type]  # a fake client
    model.complete(system="s", tools=TOOLS, messages=[], allow_tools=True)
    request = fake.requests[0]
    assert not {"thinking", "output_config"} & set(request)  # Haiku answers these with a 400
    assert request["model"] == name
    assert request["tools"][-1]["cache_control"] == {"type": "ephemeral"}  # caching is unchanged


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


def api_error(status: int = 400) -> anthropic.APIStatusError:
    response = httpx2.Response(
        status,
        request=httpx2.Request("POST", "https://example.invalid/v1/messages"),
        headers={"request-id": "req_test_123"},
    )
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "bad schema"}}
    return anthropic.BadRequestError("bad schema", response=response, body=body)


def test_a_failed_call_carries_class_status_type_message_and_request_id() -> None:
    failing = model_with(FakeMessages(error=api_error()))
    with pytest.raises(ModelError) as caught:
        failing.complete(system="s", tools=TOOLS, messages=[], allow_tools=True)
    failure = caught.value.failure
    assert (failure.error_class, failure.status, failure.error_type) == (
        "BadRequestError",
        400,
        "invalid_request_error",
    )
    assert failure.message == "bad schema"
    assert failure.request_id == "req_test_123"
    assert failure.describe() == (
        "BadRequestError status=400 type=invalid_request_error request_id=req_test_123: bad schema"
    )
    assert "req_test_123" in str(caught.value)


def test_a_connection_failure_has_no_status() -> None:
    down = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
    failure = failure_from(down)
    assert (failure.error_class, failure.status, failure.error_type) == (
        "APIConnectionError",
        None,
        None,
    )
    assert ModelError("plain").failure.error_class == "ModelError"
