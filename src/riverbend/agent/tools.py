"""The ten tools (R-134): schemas for the model and the code that runs them.

Tool results are projected to the fields the model needs. Slots and appointments are opaque
handles (s1, a1), so the model cannot invent a time or an id, and a date of birth or a full
confirmation code never comes back after verification (R-120).
"""

from __future__ import annotations

import hashlib
import inspect
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any

from riverbend.agent.client import ApiClient, ApiProblem
from riverbend.agent.dates import WhenError, parse_when
from riverbend.agent.events import (
    FLOW_COMPLETED,
    FLOW_STARTED,
    HANDOFF,
    EventLog,
    audit_log,
    redact,
)
from riverbend.agent.state import (
    DEFAULT_PENDING_TTL_MINUTES,
    AppointmentRef,
    ConversationState,
    Pending,
    SlotQuery,
    SlotRef,
)
from riverbend.clock import Clock

SERVER_ERROR = 500  # an HTTP status from here up is the server's failure, not a refusal

CLINIC_TOPICS = (
    "hours", "address", "directions", "parking", "phone", "public_transit", "faq",
    "appointment_types",
)  # fmt: skip
HANDOFF_REASONS = (
    "patient_request",
    "cannot_answer",
    "verification_blocked",
    "urgent_no_slot",
    "other",
)
CODE_GROUP = 4


@dataclass
class ToolResult:
    content: dict[str, Any]
    is_error: bool = False

    def text(self) -> str:
        return json.dumps(self.content, separators=(",", ":"))


def _obj(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def tool_definitions(type_ids: list[str]) -> list[dict[str, Any]]:
    """Strict JSON schemas. Appointment types come from the API, so the enum is never stale."""
    type_enum = {"type": "string", "enum": type_ids, "description": "Appointment type id."}
    slot = {"type": "string", "description": "A slot handle from find_slots, for example s2."}
    appointment = {
        "type": "string",
        "description": "An appointment handle from verify_patient or a booking, for example a1.",
    }
    tools = [
        (
            "get_clinic_info",
            "Look up one clinic fact: hours, address, directions, parking, phone, public transit, "
            "the FAQ (what to bring, arrival time, cancellation policy) or the appointment types "
            "with their lengths. Use it for any clinic question and to explain the types. "
            "Never answer a clinic fact from memory. If the result lacks the answer, say you do "
            "not know and offer request_handoff.",
            _obj({"topic": {"type": "string", "enum": list(CLINIC_TOPICS)}}, ["topic"]),
        ),
        (
            "check_insurance",
            "Check whether the clinic accepts an insurance plan. Result 'accepted' means yes; "
            "'clarify' means the name is close to the listed candidates, so ask which one the "
            "patient means; 'not_listed' means the plan is not accepted. It cannot say what a "
            "plan covers: refer coverage questions to the insurer or billing and offer a handoff.",
            _obj(
                {
                    "plan": {
                        "type": "string",
                        "description": "The plan name as the patient said it.",
                    }
                },
                ["plan"],
            ),
        ),
        (
            "find_slots",
            "Find up to five open slots for an appointment type. Pass the patient's own words in "
            "'when', for example 'next Tuesday afternoon' or 'after 3 on December 14'; code turns "
            "them into dates, so never work out dates yourself. Set next_range to true, with the "
            "same type, when none of the offered slots suit, to search the next period. Offer "
            "only slots this tool returns. An error 'unclear_date' means ask the patient again.",
            _obj(
                {
                    "type": type_enum,
                    "when": {"type": "string", "description": "The patient's words about timing."},
                    "next_range": {
                        "type": "boolean",
                        "description": "Continue after the last search.",
                    },
                },
                ["type", "when", "next_range"],
            ),
        ),
        (
            "verify_patient",
            "Verify the patient before cancelling, rescheduling or confirming. Use method 'code' "
            "with the confirmation code, or method 'identity' with the patient's full name and "
            "date of birth (YYYY-MM-DD). Returns the patient's appointments as handles. "
            "'not_found' means the details did not match; it never says which part was "
            "wrong. After "
            "'session_blocked', stop trying and offer request_handoff.",
            _obj(
                {
                    "method": {"type": "string", "enum": ["code", "identity"]},
                    "code": {"type": ["string", "null"]},
                    "name": {"type": ["string", "null"]},
                    "date_of_birth": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                },
                ["method", "code", "name", "date_of_birth"],
            ),
        ),
        (
            "prepare_booking",
            "Prepare a new booking and get the read-back. Use only after the patient chose a slot "
            "and gave the PATIENT's full name and date of birth (YYYY-MM-DD); ask first whether "
            "the appointment is for the person typing. Nothing is booked yet: read the result "
            "back and ask the patient to say yes. 'too_many_upcoming_appointments' means the "
            "patient already has the maximum: say so, then offer to cancel or reschedule one "
            "(verify first) or a handoff.",
            _obj(
                {
                    "type": type_enum,
                    "slot": slot,
                    "name": {"type": "string"},
                    "date_of_birth": {"type": "string", "description": "YYYY-MM-DD"},
                },
                ["type", "slot", "name", "date_of_birth"],
            ),
        ),
        (
            "prepare_reschedule",
            "Prepare moving a verified patient's appointment to a slot of the SAME type. Nothing "
            "changes yet: read the result back and ask for yes. 'type_change_not_allowed' means "
            "the patient wants a different type, which is a cancellation plus a new booking: "
            "say so.",
            _obj({"appointment": appointment, "slot": slot}, ["appointment", "slot"]),
        ),
        (
            "prepare_cancel",
            "Prepare cancelling a verified patient's appointment. Nothing changes yet: read the "
            "result back, mention the notice policy it includes, and ask for yes.",
            _obj({"appointment": appointment}, ["appointment"]),
        ),
        (
            "prepare_confirm",
            "Prepare recording that a verified patient will attend an upcoming appointment. "
            "Nothing changes yet: read the result back and ask for yes.",
            _obj({"appointment": appointment}, ["appointment"]),
        ),
        (
            "commit_pending",
            "Carry out the one pending action. Call it only in the turn after the patient clearly "
            "said yes to the read-back, with the pending_id from the prepare result. The system "
            "refuses it otherwise; do not retry a refusal, ask the patient instead. A "
            "'slot_unavailable' error means the slot was taken meanwhile: offer fresh slots.",
            _obj({"pending_id": {"type": "string"}}, ["pending_id"]),
        ),
        (
            "request_handoff",
            "Hand the patient to clinic staff. Use when you cannot answer from the data, the "
            "patient asks for a person, verification is blocked, or an urgent request has no "
            "suitable slot. Returns a reference, the clinic phone and the hours to tell the "
            "patient.",
            _obj({"reason": {"type": "string", "enum": list(HANDOFF_REASONS)}}, ["reason"]),
        ),
    ]
    return [
        {"name": name, "description": text, "input_schema": schema, "strict": True}
        for name, text, schema in tools
    ]


def format_code(code: str) -> str:
    """Show a confirmation code as two groups of four, for example SGPM-HB10 (R-147)."""
    return f"{code[:4]}-{code[4:]}" if len(code) == CODE_GROUP * 2 else code


def _dob_detail(date_of_birth: str) -> str:
    """The date of birth in words, added to a booking read-back so the patient hears everything
    that will be stored. An unreadable date adds nothing: the API rejects it with its own error."""
    try:
        born = date.fromisoformat(date_of_birth)
    except ValueError:
        return ""
    return f" Date of birth {born.day} {born:%B %Y}."


def _friendly(day: Any) -> str:
    return f"{day:%A} {day.day} {day:%B}"


def _availability_params(query: SlotQuery) -> list[tuple[str, str]]:
    params = [
        ("type", query.type_id),
        ("from", str(query.from_date)),
        ("to", str(query.to_date)),
        ("limit", "5"),
        ("spread", "true"),  # offer a spread over days and times, not five in a row
    ]
    params += [("weekdays", day) for day in query.weekdays]
    if query.part_of_day:
        params.append(("part_of_day", query.part_of_day))
    if query.after:
        params.append(("after", query.after.strftime("%H:%M")))
    if query.before:
        params.append(("before", query.before.strftime("%H:%M")))
    return params


def _error(code: str, message: str, next_step: str) -> ToolResult:
    return ToolResult({"code": code, "message": message, "next_step": next_step}, is_error=True)


@dataclass(frozen=True)
class ToolTrace:
    """One tool call as the model made it, kept in memory so evals can assert on the sequence."""

    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    is_error: bool


@dataclass
class ToolBox:
    client: ApiClient
    state: ConversationState
    clock: Clock
    events: EventLog
    pending_ttl: timedelta = timedelta(minutes=DEFAULT_PENDING_TTL_MINUTES)
    trace: list[ToolTrace] = field(default_factory=list)
    _handlers: dict[str, Callable[..., ToolResult]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        # The tools the model may call, by name. Only these are reachable from a tool call: the
        # model chooses the name, so it must never select a private helper.
        self._handlers = {
            "get_clinic_info": self._get_clinic_info,
            "check_insurance": self._check_insurance,
            "find_slots": self._find_slots,
            "verify_patient": self._verify_patient,
            "prepare_booking": self._prepare_booking,
            "prepare_reschedule": self._prepare_reschedule,
            "prepare_cancel": self._prepare_cancel,
            "prepare_confirm": self._prepare_confirm,
            "commit_pending": self._commit_pending,
            "request_handoff": self._request_handoff,
        }

    def execute(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        handler = self._handlers.get(name)
        started = time.perf_counter()
        if handler is None:
            result = _error("unknown_tool", f"There is no tool named {name}.", "Use a listed tool.")
        else:
            result = self._call(handler, arguments)
        self.trace.append(ToolTrace(name, dict(arguments), result.content, result.is_error))
        audit_log.info(
            "tool=%s args=%s ok=%s ms=%d",
            name,
            redact(arguments),
            not result.is_error,
            (time.perf_counter() - started) * 1000,
        )
        return result

    def _call(self, handler: Callable[..., ToolResult], arguments: dict[str, Any]) -> ToolResult:
        """Run a handler. Only arguments that do not fit its signature are the model's mistake; a
        TypeError raised inside the handler is a defect and is not hidden as one."""
        try:
            inspect.signature(handler).bind(**arguments)
        except TypeError:
            return _error(
                "invalid_arguments", "The arguments did not match the tool.", "Check the schema."
            )
        try:
            return handler(**arguments)
        except ApiProblem as problem:
            if problem.code == "session_blocked":
                self.state.blocked = True
            return ToolResult(problem.as_result(), is_error=True)

    # ----- reference data -----------------------------------------------------

    def _get_clinic_info(self, topic: str) -> ToolResult:
        if topic == "appointment_types":
            types = self.client.types()
            return ToolResult(
                {"types": [{"name": t["name"], "minutes": t["duration_minutes"]} for t in types]}
            )
        info = self.client.clinic_info()
        fields = {
            "hours": {
                "hours": info["hours"],
                "notes": info["hours_notes"],
                "closed_dates": info["closed_dates"],
            },
            "address": {"address": info["address"]},
            "directions": {"directions": info["directions"]},
            "parking": {"parking": info["parking"]},
            "phone": {"phone": info["phone"]},
            "public_transit": {"public_transit": info["public_transit"]},
            "faq": {"faq": info["faq"]},
        }
        return ToolResult(fields[topic])

    def _check_insurance(self, plan: str) -> ToolResult:
        result = self.client.insurance(plan)
        out: dict[str, Any] = {"result": result["result"], "candidates": result["candidates"]}
        if result["result"] == "not_listed":
            out["notes"] = result["notes"]
        return ToolResult(out)

    def _request_handoff(self, reason: str) -> ToolResult:
        result = self.client.handoff(reason)
        self.events.record(HANDOFF, self.state.session_id, reason=reason)
        return ToolResult({k: result[k] for k in ("reference", "phone", "hours")})

    # ----- slots --------------------------------------------------------------

    def _find_slots(self, type: str, when: str, next_range: bool) -> ToolResult:
        last = self.state.last_query
        if next_range and last is not None:
            start = last.to_date + timedelta(days=1)
            span = max(7, (last.to_date - last.from_date).days + 1)
            query = replace(
                last, type_id=type, from_date=start, to_date=start + timedelta(days=span - 1)
            )
        else:
            try:
                parsed = parse_when(when, self.state.today)
            except WhenError as error:
                return _error(
                    "unclear_date", str(error), "Ask the patient for a clearer day or date."
                )
            query = SlotQuery(
                type,
                parsed.from_date,
                parsed.to_date,
                tuple(sorted(parsed.weekdays)),
                parsed.part_of_day.value if parsed.part_of_day else None,
                parsed.after,
                parsed.before,
            )
        result = self.client.availability(_availability_params(query))
        self.state.last_query = query
        self.state.slots = {}
        shown = []
        for index, slot in enumerate(result["slots"], start=1):
            handle = f"s{index}"
            self.state.slots[handle] = SlotRef(handle, type, slot["start"], slot["description"])
            shown.append({"slot": handle, "when": slot["description"]})
        searched = _friendly(query.from_date)
        if query.to_date != query.from_date:
            searched += f" to {_friendly(query.to_date)}"
        out: dict[str, Any] = {
            "slots": shown,
            "searched": searched,
            "more_available": result["has_more"],
        }
        if not shown:
            out["note"] = (
                "No openings in that period. Offer to look at the next period (next_range)."
            )
        return ToolResult(out)

    # ----- verification -------------------------------------------------------

    def _verify_patient(
        self, method: str, code: str | None, name: str | None, date_of_birth: str | None
    ) -> ToolResult:
        if method == "code" and code:
            body: dict[str, Any] = {"code": code}
        elif method == "identity" and name and date_of_birth:
            body = {"name": name, "date_of_birth": date_of_birth}
        else:
            return _error(
                "invalid_arguments", "That method needs its details.", "Ask the patient for them."
            )
        result = self.client.lookup(body)
        self.state.verified = True
        self.state.grant_expires_at = datetime.fromisoformat(result["grant_expires_at"])
        shown = []
        for item in result["appointments"]:
            ref = self._remember(item)
            entry = {
                "appointment": ref.handle,
                "type": ref.type_name,
                "when": ref.description,
                "status": ref.status,
            }
            if ref.flag:
                entry["needs_attention"] = ref.flag
            shown.append(entry)
        self.state.note_appointments()
        return ToolResult({"verified": True, "appointments": shown})

    def _remember(self, item: dict[str, Any]) -> AppointmentRef:
        handle = self.state.appointment_handle(item["id"])
        ref = AppointmentRef(
            handle,
            item["id"],
            item["type_name"],
            item["description"],
            item["status"],
            item["start"],
            item["flag"],
        )
        self.state.appointments[handle] = ref
        return ref

    # ----- prepare ------------------------------------------------------------

    def _slot(self, handle: str) -> SlotRef | None:
        return self.state.slots.get(handle)

    def _prepare(
        self,
        action: str,
        method: str,
        path: str,
        body: dict[str, Any] | None,
        ref: str = "",
        detail: str = "",
    ) -> ToolResult:
        """Dry-run a change. The payload hash covers the action, the appointment *handle* and the
        body, not the appointment's random id, so the same conversation always yields the same
        pending id (which keeps recorded conversations replayable)."""
        result = self.client.change(method, path, body, dry_run=True, key=None)
        read_back = f"{result['summary']}{detail}"
        digest = hashlib.sha256(
            json.dumps({"action": action, "ref": ref, "body": body}, sort_keys=True).encode()
        ).hexdigest()
        self.state.prepares += 1
        now = self.clock.now()
        expires_at = now + self.pending_ttl
        if self.state.grant_expires_at is not None and ref:
            # A change to an existing appointment relies on the verification, so it ends with it.
            expires_at = min(expires_at, self.state.grant_expires_at)
        pending = Pending(
            action=action,
            method=method,
            path=path,
            body=body,
            payload_hash=digest,
            read_back=read_back,
            prepared_turn=self.state.turn,
            prepared_at=now,
            expires_at=expires_at,
            idempotency_key=f"{digest[:32]}-{self.state.prepares}",
        )
        self.state.pending = pending
        if self.state.flow is None:
            self.state.flow = action
            self.events.record(FLOW_STARTED, self.state.session_id, flow=action)
        out: dict[str, Any] = {
            "read_back": read_back,
            "pending_id": pending.pending_id,
            "instruction": "Read this back in plain words and ask the patient to say yes.",
        }
        if action in ("reschedule", "cancellation"):
            policy = self._notice_policy()
            if policy:
                out["notice_policy"] = policy
        return ToolResult(out)

    def _notice_policy(self) -> str | None:
        for entry in self.client.clinic_info()["faq"]:
            if "cancel" in entry["question"].casefold():
                return str(entry["answer"])
        return None

    def _unknown_handle(self, kind: str, handle: str) -> ToolResult:
        step = "Call find_slots again." if kind == "slot" else "Verify the patient first."
        return _error(
            "unknown_handle", f"There is no {kind} {handle!r} in this conversation.", step
        )

    def _prepare_booking(self, type: str, slot: str, name: str, date_of_birth: str) -> ToolResult:
        chosen = self._slot(slot)
        if chosen is None:
            return self._unknown_handle("slot", slot)
        if chosen.type_id != type:
            return _error(
                "type_mismatch",
                "That slot was found for another type.",
                "Call find_slots for this type.",
            )
        body = {"type": type, "start": chosen.start, "name": name, "date_of_birth": date_of_birth}
        return self._prepare(
            "booking", "POST", "/appointments", body, detail=_dob_detail(date_of_birth)
        )

    def _which_appointment(self, handle: str) -> ToolResult | None:
        """With several appointments the agent may not pick one: the patient's own words must name
        the one being changed (R-22). Otherwise the refusal tells the model to ask and wait."""
        if not self.state.choice_needed():
            return None
        named = self.state.patient_choice()
        if named == handle:
            return None
        if named is None:
            return _error(
                "which_appointment",
                "The patient has several appointments and has not said which one.",
                "List them by type and time, ask which one they mean, and end your turn. Prepare "
                "the change only after their answer names one.",
            )
        ref = self.state.appointments[named]
        return _error(
            "which_appointment",
            f"The patient's words point to {named} ({ref.type_name}, {ref.description}), "
            f"not {handle}.",
            f"Do not switch on your own: ask whether they mean {named} or {handle}, and end "
            "your turn.",
        )

    def _verification_ran_out(self) -> ToolResult | None:
        """The API would answer an expired verification with its usual "not found", which says
        nothing useful; the agent knows when it ends and asks to verify again instead."""
        if not self.state.verification_expired(self.clock.now()):
            return None
        return _error(
            "verification_expired",
            "The patient's verification has run out.",
            "Ask for their name and date of birth, or the confirmation code, and call "
            "verify_patient again before preparing the change.",
        )

    def _prepare_reschedule(self, appointment: str, slot: str) -> ToolResult:
        current, chosen = self.state.appointments.get(appointment), self._slot(slot)
        if current is None:
            return self._unknown_handle("appointment", appointment)
        if (expired := self._verification_ran_out()) is not None:
            return expired
        if (blocked := self._which_appointment(appointment)) is not None:
            return blocked
        if chosen is None:
            return self._unknown_handle("slot", slot)
        body = {"start": chosen.start, "type": chosen.type_id}  # the API refuses a type change
        path = f"/appointments/{current.id}"
        return self._prepare("reschedule", "PATCH", path, body, appointment)

    def _prepare_cancel(self, appointment: str) -> ToolResult:
        current = self.state.appointments.get(appointment)
        if current is None:
            return self._unknown_handle("appointment", appointment)
        if (expired := self._verification_ran_out()) is not None:
            return expired
        if (blocked := self._which_appointment(appointment)) is not None:
            return blocked
        return self._prepare(
            "cancellation", "DELETE", f"/appointments/{current.id}", None, appointment
        )

    def _prepare_confirm(self, appointment: str) -> ToolResult:
        current = self.state.appointments.get(appointment)
        if current is None:
            return self._unknown_handle("appointment", appointment)
        if (expired := self._verification_ran_out()) is not None:
            return expired
        if (blocked := self._which_appointment(appointment)) is not None:
            return blocked
        path = f"/appointments/{current.id}/confirm"
        return self._prepare("confirmation", "POST", path, None, appointment)

    # ----- commit -------------------------------------------------------------

    def _refusal(self, why: str, next_step: str) -> ToolResult:
        return _error("commit_refused", why, next_step)

    def _commit_with_one_retry(self, pending: Pending) -> dict[str, Any]:
        """Send the commit. If the connection fails, or the server answers with an error of its
        own (5xx), the change may or may not have happened, so retry once with the same
        idempotency key (a repeat returns the first result instead of acting twice). A second
        failure leaves the outcome unknown and says so, so the patient is never told the system
        is down when a booking may exist, and is not asked to book again."""
        for attempt in (1, 2):
            try:
                return self.client.change(
                    pending.method,
                    pending.path,
                    pending.body,
                    dry_run=False,
                    key=pending.idempotency_key,
                )
            except ApiProblem as problem:
                if problem.status < SERVER_ERROR:  # a refusal: the change was not made
                    self.state.pending = None
                    raise
                if attempt == 2:
                    self.state.pending = None
                    raise ApiProblem(
                        503,
                        "outcome_unknown",
                        "The request failed, so it is not known whether the change was made.",
                        "Do not make the change again. Tell the patient, and offer to check "
                        "their appointment by looking it up, or a staff handoff.",
                    ) from problem
        raise AssertionError("unreachable")  # pragma: no cover - the loop always returns or raises

    def _commit_pending(self, pending_id: str) -> ToolResult:
        pending = self.state.pending
        if pending is None:
            return self._refusal("There is nothing pending.", "Prepare the action first.")
        if pending_id != pending.pending_id:
            return self._refusal(
                "That pending_id is not the current one.", "Use the latest prepare result."
            )
        if pending.prepared_turn >= self.state.turn:
            return self._refusal(
                "The patient has not answered the read-back yet.",
                "Read it back and wait for their reply.",
            )
        if not self.state.commit_allowed:
            return self._refusal(
                "The patient's reply was not a clear yes.",
                "Ask them again; prepare again if needed.",
            )
        if self.clock.now() > pending.expires_at:
            self.state.pending = None
            return self._refusal(
                "The prepared action expired.",
                "Verify again if needed, then prepare and read back again.",
            )
        result = self._commit_with_one_retry(pending)
        self.state.pending = None
        self.state.flow = None
        self.events.record(FLOW_COMPLETED, self.state.session_id, flow=pending.action)
        ref = self._remember(result["appointment"])
        self.state.spend_choice()  # the words that named this appointment do not name the next
        self.state.note_appointments()  # a second booking means the patient must choose later
        out: dict[str, Any] = {
            "done": True,
            "appointment": ref.handle,
            "when": ref.description,
            "status": ref.status,
        }
        if result.get("code"):
            # The one time the full code is returned, as text, e.g. SGPM-HB10. How it is spoken
            # (letter by letter) is for the voice interface, not for this channel-neutral core.
            out["confirmation_code"] = format_code(result["code"])
            self.state.verified = True
        return ToolResult(out)
