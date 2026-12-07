"""The agent core: one conversation, text in and text out, with every gate in code.

It knows nothing about the CLI or voice (R-09). The model proposes; this loop disposes: safety
runs first, a commit needs a following user turn that passes is_explicit_affirmation, and
state lives here, not in the model (R-31, R-52, R-135).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from riverbend.agent.client import ApiClient
from riverbend.agent.events import (
    FLOW_ABANDONED,
    REPLY_HAS_MARKDOWN,
    REPLY_LENGTH_OVER_TARGET,
    SAFETY_TRIGGER,
    EventLog,
    audit_log,
)
from riverbend.agent.model import Model, ModelError, ModelFailure, Usage
from riverbend.agent.safety import check_safety, safety_message
from riverbend.agent.state import DEFAULT_PENDING_TTL_MINUTES, ConversationState
from riverbend.agent.tools import ToolBox, ToolResult, ToolTrace, tool_definitions
from riverbend.agent.voice import has_markdown, over_length_target, sentence_count
from riverbend.clock import Clock
from riverbend.domain.affirmation import is_explicit_affirmation

usage_log = logging.getLogger("riverbend.usage")
MAX_TOOL_CALLS_PER_TURN = 8
HISTORY_TURNS = 10
APOLOGY = "Sorry, I'm having trouble right now. I can pass you to clinic staff if you'd like."


def _with_state(last: dict[str, Any], summary: str) -> dict[str, Any]:
    """Append the state summary to the last user-role message as its own delimited block.

    The Messages API takes only user and assistant roles, so the summary rides after everything
    cached. It is built fresh for each call and never stored in the history.
    """
    block = {"type": "text", "text": f"<state>\n{summary}\n</state>"}
    content = last["content"]
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else list(content)
    return {"role": last["role"], "content": [*blocks, block]}


@dataclass(frozen=True)
class ModelCallStats:
    """One model call, for the token and latency numbers behind the caching decision (A-20)."""

    usage: Usage
    seconds: float


@dataclass
class Agent:
    model: Model
    client: ApiClient
    clock: Clock
    system_prompt: str
    pending_ttl_minutes: int = DEFAULT_PENDING_TTL_MINUTES
    events: EventLog = field(default_factory=EventLog)
    stats: list[ModelCallStats] = field(default_factory=list)
    model_errors: list[ModelFailure] = field(default_factory=list)
    state: ConversationState = field(init=False)
    _history: list[list[dict[str, Any]]] = field(default_factory=list, init=False)
    _tools: list[dict[str, Any]] = field(default_factory=list, init=False)
    _box: ToolBox = field(init=False)
    _zone: ZoneInfo = field(init=False)

    def __post_init__(self) -> None:
        info = self.client.clinic_info()
        types = self.client.types()
        self._zone = ZoneInfo(info["time_zone"])
        local = self.clock.now().astimezone(self._zone)
        self.state = ConversationState(
            self.client.session_id, local.date(), local.tzname() or info["time_zone"]
        )
        self._tools = tool_definitions([t["id"] for t in types])
        self._box = ToolBox(
            self.client,
            self.state,
            self.clock,
            self.events,
            timedelta(minutes=self.pending_ttl_minutes),
        )

    # ----- public ---------------------------------------------------------------

    @property
    def trace(self) -> list[ToolTrace]:
        """Every tool call so far, in order."""
        return self._box.trace

    def handle(self, text: str) -> str:
        """Process one patient message and return the reply to speak or print."""
        state = self.state
        state.turn += 1
        state.note_patient_text(text)
        local = self.clock.now().astimezone(self._zone)
        state.today, state.zone_label = local.date(), local.tzname() or ""
        state.notes = []
        kind = check_safety(text)
        if kind is not None:
            state.pending = None
            self.events.record(SAFETY_TRIGGER, state.session_id, kind=kind.value)
            return safety_message(kind)
        self._apply_affirmation_gate(text)
        reply = self._converse(text)
        if has_markdown(reply):
            self.events.record(REPLY_HAS_MARKDOWN, state.session_id)
        if over_length_target(reply):
            self.events.record(
                REPLY_LENGTH_OVER_TARGET, state.session_id, sentences=sentence_count(reply)
            )
        return reply

    def interrupt(self) -> None:
        """The patient talked over a read-back (voice barge-in): it cannot count as heard, so the
        pending action is dropped and must be prepared and read back again (R-143)."""
        if self.state.pending is not None:
            self.state.pending = None
            self.state.notes.append("The read-back was interrupted, so nothing is pending.")

    def close(self) -> None:
        """End of conversation: a flow that never finished counts as abandoned."""
        if self.state.flow is not None:
            self.events.record(FLOW_ABANDONED, self.state.session_id, flow=self.state.flow)
            self.state.flow = None

    # ----- the gate -------------------------------------------------------------

    def _apply_affirmation_gate(self, text: str) -> None:
        """The first user turn after a prepare decides whether a commit may follow (R-31)."""
        state = self.state
        state.commit_allowed = False
        pending = state.pending
        if pending is None or pending.prepared_turn >= state.turn:
            return
        if is_explicit_affirmation(text, pending.action):
            state.commit_allowed = True
        else:
            state.pending = None
            state.notes.append(
                "The patient's reply was not a clear yes, so the pending action was dropped. "
                "If they still want it, prepare it again and read it back."
            )

    # ----- the loop -------------------------------------------------------------

    def _converse(self, text: str) -> str:
        turn: list[dict[str, Any]] = [{"role": "user", "content": text}]
        calls_made = 0
        while True:
            allow_tools = calls_made < MAX_TOOL_CALLS_PER_TURN
            try:
                reply = self._ask(turn, allow_tools)
            except ModelError as error:
                self.model_errors.append(error.failure)
                audit_log.error("model call failed: %s", error.failure.describe())
                self._history.append(turn)
                return APOLOGY
            if not reply.tool_calls:
                turn.append({"role": "assistant", "content": reply.content_blocks() or reply.text})
                self._finish_turn(turn)
                return reply.text or APOLOGY
            turn.append({"role": "assistant", "content": reply.content_blocks()})
            results = []
            for requested in reply.tool_calls:
                calls_made += 1
                result = self._run(requested.name, requested.input, calls_made)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": requested.id,
                        "content": f"<tool_output>{result.text()}</tool_output>",
                        "is_error": result.is_error,
                    }
                )
            turn.append({"role": "user", "content": results})

    def _run(self, name: str, arguments: dict[str, Any], calls_made: int) -> ToolResult:
        if calls_made > MAX_TOOL_CALLS_PER_TURN:
            return ToolResult(
                {
                    "code": "tool_limit",
                    "message": "Too many tool calls this turn.",
                    "next_step": "Answer the patient now with what you have.",
                },
                is_error=True,
            )
        return self._box.execute(name, arguments)

    def _ask(self, turn: Sequence[dict[str, Any]], allow_tools: bool) -> Any:
        """One model call: static system and tools first, history, then the state summary last."""
        messages = [m for past in self._history[-HISTORY_TURNS:] for m in past] + list(turn)
        messages[-1] = _with_state(messages[-1], self.state.summary(self.clock.now()))
        started = time.perf_counter()
        reply = self.model.complete(
            system=self.system_prompt, tools=self._tools, messages=messages, allow_tools=allow_tools
        )
        seconds = time.perf_counter() - started
        self.stats.append(ModelCallStats(reply.usage, seconds))
        usage_log.info(
            "in=%d out=%d cache_read=%d cache_write=%d seconds=%.2f",
            reply.usage.input_tokens,
            reply.usage.output_tokens,
            reply.usage.cache_read_tokens,
            reply.usage.cache_write_tokens,
            seconds,
        )
        return reply

    def _finish_turn(self, turn: list[dict[str, Any]]) -> None:
        self._history.append(turn)
        del self._history[:-HISTORY_TURNS]
        if self.state.pending is not None and self.state.pending.prepared_turn < self.state.turn:
            self.state.pending = None  # the reply to its read-back has been handled
