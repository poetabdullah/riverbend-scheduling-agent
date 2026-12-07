"""Which appointment the patient chose is read from their own words, never assumed (R-22)."""

from datetime import UTC, date, datetime

from riverbend.agent.state import MAX_PATIENT_MESSAGES, AppointmentRef, ConversationState

NOW = datetime(2026, 12, 7, 14, 0, tzinfo=UTC)
TUESDAY = "2026-12-15T09:00:00-07:00"
WEDNESDAY = "2026-12-16T10:00:00-07:00"


def ref(handle: str, start: str, status: str = "booked") -> AppointmentRef:
    return AppointmentRef(handle, f"id-{handle}", "Follow-up Visit", "described", status, start)


def listing(*refs: AppointmentRef, turn: int = 1) -> ConversationState:
    state = ConversationState("session-0000", date(2026, 12, 7), turn=turn)
    state.appointments = {r.handle: r for r in refs}
    state.note_appointments()
    return state


def says(state: ConversationState, text: str) -> None:
    state.turn += 1
    state.note_patient_text(text)


def two(turn: int = 1) -> ConversationState:
    return listing(ref("a1", TUESDAY), ref("a2", WEDNESDAY), turn=turn)


def test_one_appointment_never_needs_a_choice() -> None:
    state = listing(ref("a1", TUESDAY))
    assert state.choice_needed() is False
    assert state.patient_choice() is None
    assert state.choice_listed_turn is None


def test_several_need_a_choice_until_the_patient_names_one() -> None:
    state = two()
    assert state.choice_needed() is True
    assert state.patient_choice() is None
    says(state, "move it to Friday please")  # names no appointment
    assert state.patient_choice() is None
    says(state, "the wednesday one")
    assert state.patient_choice() == "a2"


def test_naming_one_in_the_same_message_that_lists_them_counts() -> None:
    state = two(turn=1)
    state.note_patient_text("cancel my Tuesday appointment, I'm Alex Doe")  # the turn-1 message
    assert state.patient_choice() == "a1"


def test_the_newest_message_that_names_one_wins() -> None:
    state = two()
    says(state, "the tuesday one")
    says(state, "sorry, I mean the wednesday one")
    assert state.patient_choice() == "a2"
    says(state, "thanks")  # a message that names nothing does not undo the choice
    assert state.patient_choice() == "a2"


def test_words_from_before_they_were_listed_are_ignored() -> None:
    state = ConversationState("session-0000", date(2026, 12, 7))
    state.turn = 1
    state.note_patient_text("I had a tuesday appointment once")
    state.turn = 3
    state.appointments = {"a1": ref("a1", TUESDAY), "a2": ref("a2", WEDNESDAY)}
    state.note_appointments()
    assert state.choice_listed_turn == 3
    assert state.patient_choice() is None


def test_listing_the_same_set_again_keeps_the_choice() -> None:
    state = two(turn=1)
    says(state, "the tuesday one")
    state.note_appointments()
    assert state.choice_listed_turn == 1
    assert state.patient_choice() == "a1"


def test_a_new_appointment_starts_the_choice_again() -> None:
    state = two(turn=1)
    says(state, "the tuesday one")
    state.turn = 5
    state.appointments["a3"] = ref("a3", "2026-12-18T14:00:00-07:00")
    state.note_appointments()
    assert state.choice_listed_turn == 5
    assert state.patient_choice() is None  # the earlier choice was about the earlier set


def test_cancelling_down_to_one_clears_the_need() -> None:
    state = two()
    state.appointments["a2"] = ref("a2", WEDNESDAY, status="cancelled")
    state.note_appointments()
    assert state.choice_needed() is False
    assert state.choice_listed_turn is None
    assert [r.handle for r in state.active_appointments()] == ["a1"]


def test_only_the_most_recent_messages_are_kept() -> None:
    state = two()
    for number in range(MAX_PATIENT_MESSAGES + 5):
        says(state, f"message {number}")
    assert len(state.patient_words) == MAX_PATIENT_MESSAGES
    assert state.patient_words[-1][1] == f"message {MAX_PATIENT_MESSAGES + 4}"


def test_the_summary_tells_the_model_to_ask_and_then_what_the_patient_chose() -> None:
    state = two()
    assert "several appointments (a1, a2): ask which one they mean" in state.summary(NOW)
    says(state, "the wednesday one")
    assert "their words point to a2" in state.summary(NOW)
    assert "ask which one" not in state.summary(NOW)


def test_a_choice_is_spent_when_the_change_is_made() -> None:
    state = listing(
        ref("a1", TUESDAY), ref("a2", WEDNESDAY), ref("a3", "2026-12-18T14:00:00-07:00")
    )
    says(state, "the second one")
    assert state.patient_choice() == "a2"
    state.appointments["a2"] = ref("a2", WEDNESDAY, status="cancelled")
    state.spend_choice()
    state.note_appointments()
    assert state.patient_choice() is None  # two are left, and nobody has said which
    assert state.choice_needed() is True
