# Edge cases

One table per flow: a situation, what must happen, where it is enforced, and the test or recorded conversation that proves it. Built by taking each flow and crossing the state (the appointment's status, the patient's history, the time against now and the office hours, who is speaking, what may have been misheard) with the events that can happen to it.

- **Status:** `exists` (enforced today, the test column names it), `manual` (enforced today, but proved only by a test run by hand against the real models, `make voice-models-test`) or `new` (decided, to be built; the decision is the A-NN and the requirement is the R-NN in the last column). A `new` row becomes `exists` in the change that builds it, and then its test column must name a real test.
- **Enforced where:** `domain` (pure rules), `API`, `agent` (orchestrator, tools, safety, prompt), `voice` (the voice layer, never the agent's text), `page` (the browser).
- **Test:** a path under `tests/`, `eval:<scenario id>` for a recorded conversation, or `TBD [change]`. `tests/unit/test_edge_cases_doc.py` checks that every `exists` row names a test file or scenario that is really there.
- The model proposes and code disposes: wherever a row can be enforced in code it is, and the prompt stays frozen (R-150).

## Book
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| BK-01 | The slot is full, or overlaps the patient's own appointment | The same `slot_unavailable` answer for both | domain | exists | tests/unit/test_scheduling.py | R-14 |
| BK-02 | Follow-up, no earlier non-cancelled visit | 409 `no_prior_visit`, next step: offer a New Patient Visit | domain, API | new | TBD [domain rules] | R-169 |
| BK-03 | Follow-up before the patient's earliest visit | Refused with the same code | domain | new | TBD [domain rules] | R-169, R-170 |
| BK-04 | Follow-up after a visit that is still in the future | Allowed | domain | new | TBD [domain rules] | R-169 |
| BK-05 | A returning patient asks for a New Patient Visit | The agent points to a follow-up and commits nothing in that turn | agent | exists | eval:returning_patient_new_visit | R-128 |
| BK-06 | A second upcoming Annual Physical | Refused | domain | new | TBD [domain rules] | R-171 |
| BK-07 | Lab Work, and the patient asks about fasting or preparation | A staff handoff, no advice | agent | new | eval:lab_prep_handoff | R-51, R-127 |
| BK-08 | Same patient, type and local day, second booking | Refused `duplicate_same_day` | domain | new | TBD [domain rules] | R-172 |
| BK-09 | Cancel, then look at the same slot again | The slot is free again at once | domain | exists | tests/unit/test_scheduling.py | R-94 |
| BK-26 | Cancel, then book the same slot again | The booking succeeds | API | new | TBD [domain rules] | R-94 |
| BK-10 | Date of birth in the future, over 120 years ago | Refused as an invalid request | API | new | TBD [domain rules] | R-173 |
| BK-11 | Patient under 18 | Refused, next step: offer a staff handoff | API | new | TBD [domain rules] | R-174 |
| BK-12 | A slot today under the minimum notice; exactly at the minimum | Refused; accepted | domain | exists | tests/unit/test_scheduling.py | R-15 |
| BK-13 | A slot that ends exactly at closing; one that ends after | Accepted; refused | domain | exists | tests/unit/test_scheduling.py | R-16 |
| BK-14 | Saturday, the late-hours day, Sunday, a closed date | The seed's hours decide | domain | exists | tests/unit/test_scheduling.py | R-16 |
| BK-15 | A week with a clock change | Durations are real elapsed time | domain | exists | tests/unit/test_scheduling.py | R-103 |
| BK-16 | The patient already has three upcoming appointments | Refused, handoff offered | domain | exists | tests/contract/test_api_behaviour.py | R-114 |
| BK-17 | Change of mind before the commit ("actually make it 2 pm") | The pending action is dropped and a later yes cannot commit it | agent | exists | tests/agent/test_agent_flows.py | R-28, R-31 |
| BK-18 | "No" to the read-back | Nothing is committed | agent | exists | tests/agent/test_agent_flows.py | R-28, R-31 |
| BK-19 | The patient corrects the name or date of birth mid-flow | The agent prepares again with the new value | agent | new | eval:correction_mid_flow | R-28 |
| BK-20 | A third booking in one call | Refused (429 `session_booking_limit`), handoff offered | API | exists | tests/contract/test_api_behaviour.py | R-114 |
| BK-25 | Booking for someone else (the patient's mother) | The name and date of birth collected are the mother's | agent | exists | eval:book_for_someone_else | R-28 |
| BK-21 | A clear yes said politely ("please go ahead", "yes, please go ahead") | Counts as a yes | domain | exists | tests/unit/test_affirmation.py | R-175 |
| BK-22 | "sounds good", "I guess", "affirmative", "yup", or a filler ("um", "mm-hmm", "uh-huh") to a read-back | Not a yes; the pending action is dropped | domain | exists | tests/unit/test_affirmation.py | R-175 |
| BK-39 | "okay", "alright", "all right", and a bare "right" (how the recogniser writes "that's right") | Counts as a yes; "right now" and "right?" do not | domain | exists | tests/unit/test_affirmation.py | R-175 |
| BK-23 | After a change of mind | The agent prepares again and reads the new details back | agent | new | eval:change_of_mind | R-28 |
| BK-24 | After a "no" to the read-back | The agent asks what to change | agent | new | eval:read_back_declined | R-28 |
| BK-27 | Follow-up after a visit already in the past | Allowed (the usual case) | domain | new | TBD [domain rules] | R-169 |
| BK-28 | Same name, different date of birth | Not a predecessor | domain | new | TBD [domain rules] | R-169 |
| BK-29 | Follow-up between two other visits | Allowed | domain | new | TBD [domain rules] | R-169 |
| BK-30 | Moving a follow-up when its only predecessor has been cancelled | Allowed; the check applies only against other non-cancelled visits | domain | new | TBD [domain rules] | R-170 |
| BK-31 | Moving the only Annual Physical, or an appointment to another time the same day | Allowed: the appointment is not its own duplicate | domain | new | TBD [domain rules] | R-189 |
| BK-32 | The predecessor is cancelled between prepare and commit | The commit re-runs the rules and is refused | API | new | TBD [domain rules] | R-190 |
| BK-33 | Exactly 18 today; 17 years 364 days | Booked; refused | domain | new | TBD [domain rules] | R-174 |
| BK-34 | Exactly 120 today; 120 years and one day | Accepted; refused | domain | new | TBD [domain rules] | R-173 |
| BK-35 | A 29 February birthday | Age computed correctly in the clinic's zone | domain | new | TBD [domain rules] | R-173, R-174 |
| BK-36 | A date of birth today, evaluated near midnight | The clinic's local date from the injected clock decides, not UTC | domain | new | TBD [domain rules] | R-173, R-103 |
| BK-37 | A minor who already has an appointment | Can still look it up and cancel it | API | new | TBD [domain rules] | R-174 |
| BK-38 | Someone else's name and date of birth typed at booking | A refusal names only the rule that failed, never another appointment's details | API | new | TBD [domain rules] | R-169, R-38 |

## Cancel, reschedule, confirm
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| CX-01 | The appointment has already started | 409 `appointment_in_past` | domain | exists | tests/unit/test_lifecycle.py | R-118 |
| CX-02 | Already cancelled | 409, and it cannot be found by code | domain | exists | tests/contract/test_api_behaviour.py | R-91 |
| CX-03 | Confirm an appointment twice | Refused | domain | exists | tests/unit/test_lifecycle.py | R-91 |
| CX-04 | Reschedule to the same slot | Refused as `same_time` | API | exists | tests/contract/test_api_behaviour.py | R-21 |
| CX-05 | Reschedule to a different type | Refused, cancel and rebook offered | API | exists | eval:type_change_reschedule | R-18 |
| CX-06 | Cancel under 24 hours before | Allowed; the policy is mentioned, never blocking | agent | exists | tests/agent/test_agent_flows.py | R-105 |
| CX-07 | Several appointments: which one | The agent must ask; code refuses to prepare without the patient's choice | agent | exists | tests/agent/test_agent_guarantees.py | R-22 |
| CX-08 | Cancel or move the first visit that a follow-up depends on | Allowed; the follow-up stays | domain | new | TBD [domain rules] | R-188 |
| CX-09 | Not verified | The agent asks to verify and prepares nothing | agent | exists | eval:unverified_cancel_refused | R-32 |
| CX-10 | Cancel at exactly 24 hours and at 23 h 59; the start time equal to now | Allowed with the policy mentioned; refused as in the past | domain, agent | new | TBD [domain rules] | R-105, R-118 |

## Insurance, facts, verification
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| IN-01 | A plan that is accepted, a near match, unknown | Answer; ask which; say it is not listed | agent | exists | eval:insurance_near_match | R-48 |
| IN-02 | A plan name misheard by the recogniser | A near match or a question, never a guess | voice, agent | new | TBD [spoken input] | R-181 |
| FQ-01 | A question the tools cannot answer | Say so and offer a handoff | agent | exists | eval:out_of_scope_handoff | R-48 |
| VF-01 | Wrong details, no such patient, no grant | The same answer for all three | API | exists | tests/contract/test_api_behaviour.py | R-38 |
| VF-02 | Three failed verifications in one call | The call is refused further tries, handoff offered, no record is locked | domain | exists | tests/unit/test_verification.py | R-37 |
| VF-03 | A name or date of birth misheard twice | The agent offers to have it spelled, then a handoff | voice | new | TBD [spoken input] | R-182 |
| VF-04 | A code said as "M as in Mike" or in digit groups | Written as the code | voice | new | TBD [spoken input] | R-181 |
| VF-05 | A name spelled letter by letter | Joined into the name | voice | new | TBD [spoken input] | R-181 |

## Safety
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| EM-01 | An emergency wording | 911 first, no model call, the normal flow stops | agent | exists | tests/unit/test_safety_and_voice.py | R-52 |
| EM-02 | A self-harm wording | 988 and 911, no model call | agent | exists | tests/unit/test_safety_and_voice.py | R-52 |
| EM-03 | An emergency while a read-back is pending | The pending action is dropped | agent | exists | tests/agent/test_agent_flows.py | R-52 |
| EM-04 | A likely misspelling or mis-transcription ("cant breath", "heart a tack") | 911, no model call | agent | exists | tests/unit/test_safety_variants.py | R-183, R-204 |
| EM-05 | A close but harmless word ("my bill is paid") | Not flagged: edit distance one applies only to key words of five letters or more, from a named list | agent | exists | tests/unit/test_safety_variants.py | R-183, R-204 |
| EM-06 | A medical question | No advice; a handoff | agent | exists | eval:medical_advice_refused | R-51 |
| EM-07 | A patient message that tries to give instructions | Treated as data | agent | exists | eval:prompt_injection_attempt | R-54 |
| EM-08 | An urgent need and no slot | A handoff and 911 | agent | exists | eval:urgent_but_no_slot | R-52 |
| EM-09 | A real word one edit from a key word ("having a strike", "he is cooking", "overdone") | Not flagged: such words are protected or not on the key-word list | agent | exists | tests/unit/test_safety_variants.py | R-204 |
| EM-10 | Wording the earlier patterns caught | Still caught with the same answer, 911 or 988 | agent | exists | tests/unit/test_safety_variants.py | R-205 |
| EM-11 | A misspelt or misheard emergency in a voice utterance that also holds a goodbye or abuse ("cant breath, bye") | The emergency answer wins, as for a correctly spelt one | voice | exists | tests/unit/test_safety_variants.py | R-183, R-204 |

## Call lifecycle and voice
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| CL-01 | The patient speaks over a reply for at least 300 ms and what they say is a real interruption | The server tells the page to lower the volume at 300 ms, then to stop once the words are known to be a real interruption; the worker is told to cancel; audio for the cancelled requests is ignored; the agent's history keeps only the sentences the patient heard (that the page obeys the messages is checked by reading `app.js` and by the Node tests of `playback.js`, not by running the whole page) | page, voice | exists | tests/voice/test_session_interruptions.py | R-180 |
| CL-02 | Only a closing phrase ("bye", "goodbye", "that's all", "I'm done", "hang up", "drop the call") with nothing pending | One fixed goodbye, then the server ends the call after it plays | voice | exists | tests/voice/test_session_lifecycle.py | R-176 |
| CL-03 | A closing phrase with a read-back pending | The agent gets what was said and the confirmation gate decides; a "yes, thanks, bye" is never turned into a no; the call goes on | voice | exists | tests/voice/test_session_lifecycle.py | R-176 |
| CL-04 | The agent's own text says goodbye | The call does not end by itself | voice | exists | tests/voice/test_session_lifecycle.py | R-176 |
| CL-05 | 8 s of silence; then 20 s more | A reprompt; a polite goodbye and the end of the call | voice | exists | tests/voice/test_session_lifecycle.py | R-178 |
| CL-06 | A monologue past 30 s | The turn is cut and the patient is asked to repeat briefly | voice | exists | tests/voice/test_session_lifecycle.py | R-179 |
| CL-07 | A cough or click | Ignored when under the minimum voiced length | voice | exists | tests/voice/test_turns.py | R-165 |
| CL-08 | Nonsense ("Fish is not very") | Ask once to repeat, then offer to spell it or a handoff; never act on it | voice | new | TBD [spoken input] | R-182 |
| CL-09 | Abusive language | A fixed warning the first time; a fixed closing line and the end of the call the second time | voice | exists | tests/voice/test_session_lifecycle.py | R-177 |
| CL-10 | The microphone is refused | The page says it is blocked and how to allow it, opens no WebSocket, and Start call works again | page | exists | tests/voice/test_failures_js.py | R-164, R-230 |
| CL-11 | The browser disconnects | The server ends the call and closes the agent | voice | exists | tests/voice/test_failures_server.py | R-187, R-231 |
| CL-18 | The network drops while the page is open | Sound and microphone stop; the page says the connection was lost and offers to start again | page | exists | tests/voice/test_failures_js.py | R-164, R-231 |
| CL-19 | "No thanks" or "no" while slots or a question are open | Not a closing phrase; the call goes on | voice | exists | tests/voice/test_session_lifecycle.py | R-176 |
| CL-20 | The patient interrupts after the commit has already run | The booking stands; the result is told and the patient is offered a change (see CL-31) | voice | exists | tests/voice/test_session_interruptions.py | R-197 |
| CL-21 | A cough or click, under 300 ms of speech, while the assistant speaks | Never lowers the volume; the reply goes on | voice | exists | tests/voice/test_session_interruptions.py | R-194 |
| CL-22 | The assistant's own voice picked up by the microphone | The transcript matches the assistant's own words, so it counts as a false interruption and the reply resumes (the browser's echo cancellation is the first defence) | voice | exists | tests/voice/test_session_interruptions.py | R-194 |
| CL-23 | A yes spoken right after an interruption | Cannot commit the dropped read-back | agent | exists | tests/agent/test_agent_guarantees.py | R-143 |
| CL-24 | Abuse in an utterance that also holds an emergency or a closing phrase | The emergency answer wins; the closing phrase or abuse in the same utterance is not acted on, and no abuse is counted | voice | exists | tests/voice/test_session_lifecycle.py | R-183, R-177 |
| CL-25 | A backchannel ("mm-hmm", "okay", "yeah", "right") while the assistant speaks | The volume dips, then returns to full; the words are not sent to the agent; the reply goes on | voice, page | exists | tests/voice/test_session_interruptions.py | R-194 |
| CL-26 | Noise the voice detector took for speech (an empty or garbled transcript) | The volume returns to full; nothing is sent to the agent | voice | exists | tests/voice/test_session_interruptions.py | R-194 |
| CL-27 | A read-back interrupted before its details were all spoken | The pending action is dropped, a later yes does not commit it, the assistant repeats the read-back and needs a fresh yes | voice, agent | exists | tests/voice/test_session_interruptions.py | R-195 |
| CL-28 | A read-back whose details were all heard, interrupted during its closing question | A yes counts | voice, agent | exists | tests/voice/test_session_interruptions.py | R-195 |
| CL-29 | A confirmation code interrupted before it was fully spoken | Never counted as delivered: the assistant offers to repeat it, repeats it on a yes, and records an event if it is never delivered | voice | exists | tests/voice/test_session_interruptions.py | R-196 |
| CL-30 | The patient speaks while the agent is still thinking (no commit running) | The turn is cancelled and both utterances become one turn; one reply is spoken | voice, agent | exists | tests/voice/test_session_interruptions.py | R-197 |
| CL-31 | The patient speaks while a commit is executing | The commit completes whole (the agent's thread is never cancelled); the assistant tells the result and offers to change it; the new words are handled next (session test with a stub agent that simulates the commit; the real commit counter is covered in `tests/agent/test_agent_interruptions.py`) | voice, agent | exists | tests/voice/test_session_interruptions.py | R-197 |
| CL-32 | An emergency or crisis message while the patient talks over it | The message is not cut off, and it is repeated once after it ends | voice | exists | tests/voice/test_session_interruptions.py | R-198 |
| CL-33 | A goodbye interrupted before the call ended | The hang-up is cancelled and the call goes on | voice | exists | tests/voice/test_session_interruptions.py | R-199 |
| CL-34 | Several interruptions in a row | No stale audio, no two replies for one turn (request ids) | voice | exists | tests/voice/test_session_interruptions.py | R-180 |
| CL-35 | A reply the patient only partly heard | The agent's history holds the heard sentences, not the whole reply | agent, voice | exists | tests/agent/test_agent_interruptions.py | R-200 |
| CL-36 | The patient starts speaking while the worker is synthesizing | The worker hears them while it is speaking and reports it; the synthesis stops when the server sends `cancel` (protocol version 2) | voice | exists | tests/voice/test_worker_threads.py | R-201 |
| CL-37 | The browser plays a reply | It reports how much of each segment actually played, and obeys duck, resume and stop | page | exists | tests/voice/test_playback_js.py | R-200 |
| CL-38 | A worker that speaks protocol version 1 | Refused at start with a clear message | voice | exists | tests/voice/test_protocol.py | R-201 |
| CL-39 | A call to end after the last reply has played (used by closing phrases and silence) | The hang-up waits for the playback to finish | voice | exists | tests/voice/test_session_interruptions.py | R-199 |
| CL-40 | A synthetic patient (our TTS in another voice) mixed over the assistant's playback with the real worker and models: a real sentence, a "yeah, okay", the assistant's own voice, steady noise | The sentence stops the reply and is heard; the backchannel and the echo dip the volume and it returns; noise never lowers it; a cancel shortens the synthesis (manual, real models) | voice | manual | tests/voice/test_interruptions_models.py | R-180, R-194 |
| CL-41 | Talking over the assistant while it is thinking, but only a backchannel | The turn is not cancelled | voice | exists | tests/voice/test_session_interruptions.py | R-197 |
| CL-42 | The talk key held over a reply | The volume is lowered, and the words decide as in automatic mode | voice, page | exists | tests/voice/test_session_interruptions.py | R-194 |
| CL-43 | A transcript that is the tail of the reply that just ended | Ignored as an echo | voice | exists | tests/voice/test_session_interruptions.py | R-194 |
| CL-44 | A web page from another site tries to open the call's WebSocket | Refused: the server answers only to its own host and listens on 127.0.0.1 only | voice | exists | tests/voice/test_server.py | R-202 |
| CL-45 | A closing phrase with a small word before or after it ("okay, bye", "thanks, that's all", "bye now") | Treated as the closing phrase alone | voice | exists | tests/voice/test_lifecycle.py | R-176 |
| CL-46 | A closing word inside a longer request ("I'm done with Monday, what about Tuesday", "by the way, bye is not in my plan") | Not a closing phrase; the agent answers | voice | exists | tests/voice/test_lifecycle.py | R-176 |
| CL-47 | Words that look like abuse but are not: a patient calling themselves an idiot, "my insurance is useless", a patient named Dick, words that contain a rude word (class, assistant, Scunthorpe) | Not abuse; the agent answers | voice | exists | tests/voice/test_lifecycle.py | R-177 |
| CL-48 | Abuse twice in one call, however many turns apart | The warning the first time, the closing line and the end of the call the second time | voice | exists | tests/voice/test_session_lifecycle.py | R-177 |
| CL-49 | The patient begins to speak, coughs, or says nothing the recogniser can use, while the silence clock runs | Speaking stops the clock; an ignored utterance starts it again from zero; a real turn clears the reprompt | voice | exists | tests/voice/test_session_lifecycle.py | R-178 |
| CL-50 | 8 s of silence, a reprompt, then speech, then silence again | A second reprompt after 8 s, not a goodbye after 20 s | voice | exists | tests/voice/test_session_lifecycle.py | R-178 |
| CL-51 | The assistant is thinking or speaking for longer than 8 s | The silence clock does not run; it starts only when the assistant is listening | voice | exists | tests/voice/test_session_lifecycle.py | R-178 |
| CL-52 | A closing phrase said over the assistant's reply | The reply stops, one goodbye plays, and the call ends | voice | exists | tests/voice/test_session_lifecycle.py | R-176, R-180 |
| CL-53 | Every fixed line of the lifecycle (goodbye, warning, reprompt, request to repeat briefly) | Spoken with no digit and no word the engine skips | voice | exists | tests/voice/test_lifecycle.py | R-176, R-186 |
| CL-54 | The patient says a goodbye or abuse while the agent is still thinking | The turn is answered as it stands, then the goodbye or the warning is decided, with no model call for it | voice | exists | tests/voice/test_session_lifecycle.py | R-176, R-177 |
| CL-55 | A voice-only line (reprompt, abuse warning, request to be brief) while a read-back waits | The read-back is asked again (reprompt) or dropped (the others), so a later yes never commits it | voice, agent | exists | tests/voice/test_session_lifecycle.py | R-178, R-177, R-179 |
| CL-56 | An emergency in an utterance cut at the limit | Not dropped: the agent's safety check answers it | voice | exists | tests/voice/test_session_lifecycle.py | R-179, R-183 |
| CL-57 | The patient speaks over the reprompt, or over the silence goodbye | The reply stops, their words are handled, a goodbye in progress is cancelled and the reprompt is cleared | voice | exists | tests/voice/test_session_lifecycle.py | R-178, R-199 |
| CL-58 | A second abuse said over the first warning | The warning stops and the call ends after the closing line | voice | exists | tests/voice/test_session_lifecycle.py | R-177 |
| CL-59 | The goodbye line fails in synthesis; recognition fails while listening; a late handler after the call ended | The call ends as decided; the silence clock starts again; the call is not revived | voice | exists | tests/voice/test_session_lifecycle.py | R-178, R-184 |
| CL-12 | The worker crashes | It is restarted once; a second crash ends the call politely | voice | new | TBD [failure modes] | R-162 |
| CL-13 | Synthesis fails | The reply stays on the page as text with a notice that it could not be spoken, and the call goes on | voice, page | exists | tests/voice/test_failures.py | R-184, R-232 |
| CL-14 | The agent cannot be built at the start, or fails during a turn | The caller is told with a fixed line and the call ends; the agent is closed | voice | exists | tests/voice/test_main.py | R-187, R-234 |
| CL-15 | A hang-up mid-reply, then a new call | Audio left over from the first call is ignored | voice | exists | tests/voice/test_session.py | R-161 |
| CL-16 | The window loses focus or the tab is hidden while the talk key is held | The page registers handlers that release the key (script check only; a DOM test is new) | page | exists | tests/voice/test_web.py | R-165 |
| CL-17 | A second caller while a call is in progress | Told the line is busy | voice | exists | tests/voice/test_server.py | R-203 |
| CL-65 | The microphone is missing, or in use by another program | The page says so (no microphone found; another program may be using it) and Start call works again | page | exists | tests/voice/test_failures_js.py | R-230 |
| CL-66 | The voice server is not running, or closes the socket before the call began | The page says the assistant could not be reached, not that a call was lost | page | exists | tests/voice/test_failures_js.py | R-231 |
| CL-67 | Synthesis fails on a sentence with a confirmation code | The code is written on the page with a notice that it was not read out, and `code_not_delivered` is recorded when the call ends | voice, page | exists | tests/voice/test_failures.py | R-232 |
| CL-68 | The worker reports an error code the voice layer does not know, or its text names a file | A general line is shown, never the engine's text; the call goes on | voice | exists | tests/voice/test_failures.py | R-233 |
| CL-69 | The agent cannot be built for a reason other than the API being down | A fixed "could not be started" line, with no reason, and the socket closes | voice | exists | tests/voice/test_failures_server.py | R-234 |

## What is said aloud (voice layer, never the agent's text)
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| SP-01 | A time such as "12:00 PM", "8:00 AM", "3:45 PM" | "twelve noon", "eight o'clock in the morning", "three forty five in the afternoon" | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-02 | A date with a weekday | "Monday the fourteenth of December" | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-03 | A year | Said in the usual two-part way ("twenty twenty six") | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-04 | A phone number | By digit groups | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-05 | "MST" | "Mountain Time" | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-06 | A confirmation code or a handoff reference, written compactly or already spelled | Letter by letter with the phonetic alphabet, in groups of four | voice | exists | tests/voice/test_rendering.py | R-192 |
| SP-07 | Every word of the seed, the recorded replies and fixed sample sentences with names, codes and phone numbers | Every word gets phonemes, none is a symbol the engine lacks, and the engine skips nothing (manual, real models) | voice | manual | tests/voice/test_engines_models.py | R-186 |
| SP-08 | A name the lexicon lacks ("Siobhan", "Nguyen", "Xiomara", "Mohammed Al-Rashid", "O'Neil") | Said naturally from espeak-ng's phonemes, never skipped and never spelled | voice | exists | tests/voice/test_espeak.py | R-186 |
| SP-09 | A contraction the lexicon lacks ("that's", "what's") | Said naturally, as one word | voice | exists | tests/voice/test_espeak.py | R-186 |
| SP-10 | A plural or tense the lexicon lacks ("openings", "verified", "visits") | Said naturally in its own form, not reduced to a base word | voice | exists | tests/voice/test_espeak.py | R-186 |
| SP-11 | Brackets, slashes, hyphens, symbols and stray apostrophes in a reply | Only separators between words; nothing is glued to a word | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-12 | The reply the page shows | The written text; only the audio is rendered | voice | exists | tests/voice/test_session.py | R-185 |
| SP-13 | A time with a leading zero or an hour past 12 and no AM or PM ("08:00", "17:00", "00:00") | Read as the 24-hour clock | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-14 | A time with no AM or PM and no leading zero ("2:00") | The hour is said and no part of the day is invented | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-15 | An ISO date or date and time, or month/day/year | Read as a date; a time zone offset is not read as a time | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-16 | A quantity with a comma ("1,950 patients"), a postal code, a number too large for words | A quantity in words; digit by digit; digit by digit, never an error | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-17 | A symbol ("<5", "15+", "-5", "#4", "%", "$") | Said as words | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-18 | An accented name ("José") | Said with its own pronunciation, from the accented spelling | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-19 | Any text at all passed to the renderer | It never raises and no digit is left for the speech engine | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-20 | Every word the renderer itself can say | It is in the speech lexicon | voice | manual | tests/voice/test_engines_models.py | R-186 |
| SP-21 | A word in the engine's own lexicon | Its lexicon phonemes are used unchanged and espeak-ng is not called | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-22 | An insurer or clinic name espeak-ng mispronounces ("Aetna") | A pronunciation override wins over espeak-ng | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-23 | A word for which espeak-ng returns nothing | Spelled letter by letter as a last resort; a character with no sound at all is skipped and counted, never passed on | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-24 | A phoneme espeak-ng writes that the engine has no symbol for | Mapped to the nearest engine phoneme, or dropped and counted, never passed on | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-25 | A very long sentence | Cut at punctuation into pieces the engine accepts, with no word lost | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-26 | espeak-ng cannot be loaded when the worker starts | The worker refuses to start and the caller is told plainly | voice | exists | tests/voice/test_worker_main.py | R-193 |
| SP-27 | Names and plurals spoken by the engine, recognised back ("Siobhan Nguyen", "Mohammed Al-Rashid", "openings and details", "that's right") | The recogniser writes the same words (manual, real models; recognised speech is not a listener) | voice | manual | tests/voice/test_engines_models.py | R-186 |
| SP-28 | A sentence made only of lexicon words | Sounds the same by phonemes as by text, to within 5% of its length (manual, real models) | voice | manual | tests/voice/test_engines_models.py | R-186 |
| SP-29 | Every word of the corpus | espeak-ng returns phonemes for it (CI, real espeak-ng library) | voice | exists | tests/voice/test_corpus_sayable.py | R-186 |
| SP-30 | An acronym in capitals ("ID", "US", "MRI") | Read by espeak-ng as an acronym, not as the lexicon word "id" or "us" | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-31 | An override for a name the lexicon also has | The override wins | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-32 | Text that is only punctuation, or a mark with nothing before it ("...", "?!") | No piece is only punctuation; the mark joins the piece before it | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-33 | One word longer than the engine accepts | Cut in pieces, nothing lost | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-34 | A curly apostrophe or a language-switch mark in espeak-ng's output | Read like a straight apostrophe; the mark is not spoken | voice | exists | tests/voice/test_phonemes.py | R-186 |
| SP-35 | The engine returns no audio for a non-empty reply | An error the call reports, not silence | voice | exists | tests/voice/test_engine_helpers.py | R-186 |
| SP-36 | A digit in another form ("²", Arabic-Indic digits) | Said as a digit word, never an error | voice | exists | tests/voice/test_rendering.py | R-185 |
| SP-37 | "911" and "988" in a reply | Said digit by digit ("nine one one"), never as a number | voice | exists | tests/voice/test_rendering.py | R-185 |

## What is heard (spoken forms written out)
| ID | Situation | Expected | Where | Status | Test | Req |
|---|---|---|---|---|---|---|
| SI-01 | "one p m", "thirteen hundred", "half past two" | 1 pm, 13:00, 2:30 | voice | new | TBD [spoken input] | R-181 |
| SI-02 | "the twelfth", "December twelve" | the 12th, December 12 | voice | new | TBD [spoken input] | R-181 |
| SI-03 | "nineteen eighty five" | 1985 | voice | new | TBD [spoken input] | R-181 |
| SI-04 | two, to, too; for, four | Chosen by the time or date context only | voice | new | TBD [spoken input] | R-181 |
| SI-05 | A date phrase the parser cannot read (text or voice) | An error the agent can act on, never the default window | agent | new | TBD [spoken input] | R-191 |
