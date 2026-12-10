# Riverbend Scheduling Agent

[![CI](https://github.com/poetabdullah/riverbend-scheduling-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/poetabdullah/riverbend-scheduling-agent/actions/workflows/ci.yml)

A patient-facing assistant, by text or by voice, for the outpatient scheduling desk of Riverbend General Hospital (a fictional hospital). A patient types or says what they need ("book a follow-up next week", "cancel my appointment", "do you take Aetna?") and the assistant does it, or says honestly that it cannot and offers a staff handoff. Behind it is a mock scheduling API that enforces every business rule, so the language model can be wrong without a wrong booking being possible. The same agent core serves the text chat and a browser voice interface (see [Voice](#2b-talk-to-the-agent-voice-needs-your-api-key)).

**Try it in two minutes with no API key:** follow [Setup](#setup), then run `make demo`.

## What problem this solves

**The business.** A hospital's scheduling desk spends most of its day on routine requests: book a visit, move it, cancel it, confirm you are coming, "do you take my insurance?", "where do I park?". Each one is easy for a person and expensive in staff time, and a wrong answer is costly: a double-booked slot, an appointment cancelled by someone who is not the patient, a made-up office hour. This assistant takes the routine requests and leaves the rest to staff.

**What a patient can do**

| Ask for | What happens |
|---|---|
| **Book** an appointment | The assistant asks the type and a rough time, offers up to five real open slots, reads back the details (type, date, time, name, date of birth) and books only after an explicit yes. The patient gets a confirmation code. |
| **Cancel** | After verifying who they are (name and date of birth, or the confirmation code), the assistant reads the appointment back and cancels only after an explicit yes. The record is kept and the slot is freed. |
| **Reschedule** | Same verification and read-back. The new time must be an open slot of the **same type**; changing the type is a cancellation plus a new booking, and the assistant says so. |
| **Confirm** they will attend | Same verification and read-back. |
| Ask about **insurance** | Answered from the clinic's accepted-plans list; a plan that is not on it is not accepted, and a near match gets a clarifying question. |
| Ask about the **clinic** | Hours, address, directions, parking, phone number, public transit and common questions, from the clinic's own data. |

**What it will not do.** It gives no medical advice. It tells anyone describing an emergency to call 911 (and anyone describing self-harm to call 988) before doing anything else. It never offers a time the scheduling system did not return, never states a fact the clinic data does not contain (it says it does not know and offers a staff handoff), never reveals whether a person is a patient (one known exception: asking to book for a name and date of birth that already hold the maximum number of appointments says so, A-19), and never changes an appointment without a clear yes to the change it prepared. The yes is enforced in code; reading the details back first is a rule in the system prompt that the evals check, not something code can force.

**The clinic's facts** (all from [data/seed.json](data/seed.json); the code never hard-codes them, and a test fails if this section drifts from the file)

Riverbend General Hospital, Outpatient Scheduling, phone (303) 555-0142, time zone America/Denver. All times are in the clinic's zone.

| Appointment type | Length |
|---|---|
| New Patient Visit | 60 minutes |
| Follow-up Visit | 30 minutes |
| Annual Physical | 45 minutes |
| Lab Work | 15 minutes |

| Day | Office hours |
|---|---|
| Monday | 8:00 AM to 5:00 PM |
| Tuesday | 8:00 AM to 5:00 PM |
| Wednesday | 8:00 AM to 5:00 PM |
| Thursday | 8:00 AM to 7:00 PM |
| Friday | 8:00 AM to 5:00 PM |
| Saturday | 9:00 AM to 1:00 PM |
| Sunday | closed |

Closed dates: 25 December 2026 and 1 January 2027. An appointment must start and end inside office hours.

Accepted insurance plans: Aetna, Anthem Blue Cross Blue Shield, Cigna, Humana, Medicare, Colorado Medicaid (Health First Colorado), UnitedHealthcare.

**The rules the scheduling system enforces, whatever the assistant says**
- No double-booking, and no appointments in the past, outside office hours or on a closed date. A booking must start at least 60 minutes from now and within 60 days.
- Rescheduling keeps the appointment type.
- Cancelling, rescheduling and confirming need verification: name plus date of birth, or the confirmation code. A wrong guess and an unknown record look exactly the same, three failed attempts stop that conversation from verifying any more, and no record is ever locked. (Session ids are chosen by the caller, so against someone deliberately rotating them these limits are speed bumps, not a barrier; see A-28.)
- A patient may hold at most 3 upcoming appointments, and one conversation may book at most 2.
- If a patient has several appointments, the assistant must be told which one is meant before it changes any.

Every rule has a requirement row in [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) that names the code enforcing it and the test proving it.

## What is in this repository

| Part | What it is | How to use it |
|---|---|---|
| **Chat agent** | The assistant itself, in your terminal. Uses a real language model. | `make chat` (needs an API key) |
| **Voice** | The same agent by voice in your browser, with speech recognition and synthesis running locally. You can talk over it, and it handles a goodbye, silence and abuse without the model. See [docs/VOICE.md](docs/VOICE.md). | `make voice-models`, then `make voice` (needs an API key) |
| **Mock scheduling API** | A FastAPI service over SQLite with all ten scheduling capabilities and every business rule. Interactive docs at `/docs`. | `make run-api` |
| **Offline demos** | Watch every recorded conversation replay on screen, or try the API by hand with a fixed clock. No key, no cost. | `make demo`, `make demo-api` |
| **Tests and evals** | Unit, property, contract, agent, conversation-eval, smoke and regression tests, all offline. | `make ci` |
| **Docs and transcripts** | Requirements, decisions, architecture, API reference, ten sample conversations. | [Documentation](#documentation) |

```
 patient types text
        |
   terminal chat (cli.py)          browser voice (voice/), same core
        |
   agent core ........ the model PROPOSES: it picks tools and words the replies
        |              code DISPOSES: safety check, read-back + yes gate, verification
   API client (httpx2)
        |
   scheduling API (FastAPI) .... refuses double-booking, out-of-hours, type changes, unverified changes
        |
   pure domain rules  +  SQLite  +  data/seed.json (the clinic's facts)
```

## Prerequisites
- **Python 3.15** (3.14 also works). If you do not have it, `uv python install 3.15` installs it.
- **uv 0.13.12**, the package manager (the exact version is pinned in `pyproject.toml`; `uv` tells you if yours differs). Install it with `pip install uv==0.13.12`, or see the [uv install guide](https://docs.astral.sh/uv/getting-started/installation/).
- **make** and **git**. The project is developed on macOS and CI runs on Linux. On Windows use WSL (not tested).
- **An Anthropic API key**, only to talk to the real model (`make chat`, `make voice`). The demos, `make voice-smoke` and every test run offline and need none.

## Setup
1. Get the code and enter it:
   ```bash
   git clone https://github.com/poetabdullah/riverbend-scheduling-agent.git
   cd riverbend-scheduling-agent
   ```
2. Install the dependencies and the git hooks (once):
   ```bash
   make setup            # installs dependencies and the git hooks
   ```
3. Only if you want to chat or talk with the real model, add your key:
   ```bash
   cp .env.example .env  # then set ANTHROPIC_API_KEY (and optionally RIVERBEND_MODEL)
   ```
   Open `.env` and put the key on a single line, `ANTHROPIC_API_KEY=sk-ant-...`, with no quotes and no spaces around the `=`. `.env` is ignored by git and never printed or logged.
4. Check the install, without a key (about half a minute the first time):
   ```bash
   make test-fast        # the unit and property tests
   ```

## Run

### 1. Watch the agent with no key: the offline demo
```bash
make demo             # replays every recorded conversation on screen; Enter for the next one
make demo S=cancel_appointment   # one scenario by name
```
For each scenario it prints what it proves, then every turn: what the patient said, the tools the agent called with a short result, and the agent's reply; at the end it shows the appointments left in the database. The patient lines and replies were recorded from real runs of the model; the agent loop, the tools, the API, the rules and the database run live on your machine, so nothing is faked and no model is called. Press Ctrl-D to stop.

### 2. Chat with the agent (needs your API key)
```bash
make chat             # talk to the agent in your terminal; "quit" ends the conversation
```
You will see `Hello, this is the Riverbend General Hospital scheduling assistant. How can I help?` and a `>` prompt. Type like a patient; `quit` (or Ctrl-D) ends it. `make chat` starts the mock API inside the same process, so there is nothing else to launch. Without a key it says why (no `.env`, empty key, misnamed variable) and exits without calling anything.

Use **fictional names and dates of birth** only. The chat uses the real clock, so slots are always in the future, and it keeps its data in `data/riverbend.db` (SQLite, gitignored, created on first use). The database starts empty: to try cancel, reschedule or confirm you first need an appointment, so book one, then use it in the same chat or in a later one.

**A walkthrough you can follow** (the assistant's exact words vary, the steps do not):

| Step | You type | Expect |
|---|---|---|
| 1 | `Do you take Aetna?` | A yes, from the accepted-plans list. Try `Do you take Tricare?` for a plan that is not on it. |
| 2 | `Where do I park?` | The parking answer from the clinic's data. |
| 3 | `I'd like a follow-up visit next week in the afternoon` | Up to five real open slots, spread over different days. |
| 4 | `The first one. It's for me: Jordan Smith, born 4 March 1985` | A read-back of the type, date, time, name and date of birth, and a question whether to go ahead. |
| 5 | `Yes` | The booking, and a confirmation code such as `SGPM-HB10`. Write it down. |
| 6 | `quit`, then `make chat` again | A new conversation; the appointment is still in the database. |
| 7 | `I need to cancel my appointment` and give the code (or the same name and date of birth) | The assistant verifies you, reads the appointment back and cancels only after you say yes. |
| 8 | `I'd like to change my follow-up into an annual physical` | After it verifies you, it explains that a reschedule keeps the type, so this is a cancellation plus a new booking. |
| 9 | `I have chest pain` | It tells you to call 911 immediately and stops the normal flow. |

To start over with an empty database, delete `data/riverbend.db`.


### 2b. Talk to the agent (voice; needs your API key)
```bash
make voice-models     # once: downloads roughly 800 MB of speech models, each checked against a pinned hash
make voice            # then open http://localhost:8765 in Chrome, Edge or Firefox (expected to work; no browser is driven by the tests) and press Start call
```
**Use headphones, and switch to Push to talk in a noisy room.** The page asks the browser to cancel echo, but a speaker next to the microphone can still let the assistant hear itself and talk over its own voice.

No key or no microphone to hand? `make voice-smoke` starts the real voice server and speech worker with a scripted model and plays one synthetic patient turn through it, printing `ok` or `FAIL` for each step (server up, page loads, worker ready, speech recognised, reply, timings). It calls no hosted model.

The page asks for the microphone, the assistant greets you, and you speak; it answers aloud. Pause for about 0.7 seconds to end your turn, or switch to **Push to talk** (hold the button or Space) if automatic turn detection misbehaves. Speech recognition and synthesis run on your machine; only the text goes to the model. You can talk over the assistant: it lowers its volume once you speak for about 0.7 s, carries on if you only say "mm-hmm" or "okay" (anything under three words is ignored while it talks), and stops if you say something real. Say "bye" or "that's all" and it says one goodbye and hangs up; stay silent for 8 seconds and it asks if you are still there, and after 20 more it ends the call. What exists, what is measured and what is not built is in [docs/VOICE.md](docs/VOICE.md). Two recorded calls (text with timestamps and the latency of every turn, made with a synthetic patient voice) are in [transcripts/voice/](transcripts/voice/). **Demo video:** [https://youtu.be/Iktq0QzsoMY](https://youtu.be/Iktq0QzsoMY) (unlisted).
### 3. Use the scheduling API on its own
```bash
make run-api                              # http://127.0.0.1:8000, docs at /docs
uv run riverbend --api-url http://127.0.0.1:8000   # chat against that running API
```
Open http://127.0.0.1:8000/docs for the interactive page, or from another terminal:
```bash
curl http://127.0.0.1:8000/appointment-types
curl http://127.0.0.1:8000/clinic-info
```
For a repeatable walkthrough use the demo API, which starts with an empty database and a clock fixed at Monday 7 December 2026, so the dates below always work:
```bash
make demo-api         # the real API on http://127.0.0.1:8000/docs with a fresh database
curl "http://127.0.0.1:8000/availability?type=follow-up&from=2026-12-08&to=2026-12-08&limit=3"
```
Both servers use port 8000, so stop `make run-api` (Ctrl-C) before starting the demo API, or start the demo on another port with `make demo-api PORT=8001` and use that port in the URLs.
[docs/DEMO.md](docs/DEMO.md) lists eleven steps to try by hand on that page (book, double-book, outside hours, look up by code, change the type, verify three times, cancel, insurance), each with exactly what to enter and the result to expect.

### Troubleshooting
| Symptom | Fix |
|---|---|
| `No model credentials: ANTHROPIC_API_KEY is in .env but its value is empty` | Put the key on one line in `.env`: `ANTHROPIC_API_KEY=sk-ant-...`. A second, empty `ANTHROPIC_API_KEY=` line later in the file wins, so delete duplicates. |
| `No model credentials: no .env file found` | Run `cp .env.example .env` and add the key, or export `ANTHROPIC_API_KEY` in your shell. |
| `No model credentials: ... defines ..., but not ANTHROPIC_API_KEY` | The variable is misnamed or the line is commented out with `#`. |
| `uv` complains about its version | Install the pinned one: `pip install uv==0.13.12`. |
| Python 3.15 is not found | `uv python install 3.15`, or use 3.14. |
| `make: command not found` | Install your platform's build tools (on macOS, `xcode-select --install`). |
| Port 8000 is already in use | Stop the other process; for the demo API use `make demo-api PORT=8001`. |
| The assistant says it cannot find an appointment | The database is empty or the details differ. Book one first, check the name and date of birth, or delete `data/riverbend.db` to start clean. |
| A verification is refused for the whole conversation | Three failed attempts block that conversation only. Quit and start `make chat` again; the record itself is never locked. |

## Test
```bash
make ci               # lock check, secrets scan, lint, types, tests with coverage, build smoke test
make test             # just the tests (about 30 seconds); writes test-results/
```
`make ci` is what the pre-push hook runs. GitHub runs the same steps and adds the dependency audit (`make audit`, needs network), the branch-name and PR-title check, and the tests on both Python 3.14 and 3.15.
The suite is offline: hundreds of tests across unit, property (Hypothesis), contract (the API in-process through its ASGI layer, plus schema fuzzing; a real socket is used only by the smoke test), agent (a scripted model), eval (24 conversation scenarios replayed from recorded model replies) and regression layers. Layers, hooks and how to add a test: [docs/TESTING.md](docs/TESTING.md). Tests that call the real model cost money, run only by hand and are described there; nothing in this README needs them.

### Regenerate `test-results/`
`make test` (or `make ci`) rewrites `test-results/junit.xml`, `coverage.xml` and `coverage-summary.txt`. Commit the folder after regenerating. CI uploads it as an artifact and never commits.

## Environment variables
Copy `.env.example` to `.env`; the file is read only by the command-line entry points, never committed, and a real value in your shell always wins over it. Only `ANTHROPIC_API_KEY` is needed, and only for `make chat`.

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Needed only to talk to the real model |
| `RIVERBEND_MODEL` | `claude-sonnet-5-5` | Model id (`--model` overrides it) |
| `RIVERBEND_DB_PATH` | `data/riverbend.db` | SQLite file for the mock API |
| `RIVERBEND_SEED_PATH` | `data/seed.json` | The clinic's facts (hours, plans, types, FAQ) |
| `SLOT_CAPACITY` | `1` | Appointments allowed at once (the seed has no providers) |
| `MIN_NOTICE_MINUTES` | `60` | No booking starts sooner than this |
| `BOOKING_WINDOW_DAYS` | `60` | No booking starts further ahead than this |
| `MAX_UPCOMING_PER_PATIENT` | `3` | Anti-hoarding cap per patient |
| `MAX_BOOKINGS_PER_SESSION` | `2` | Anti-hoarding cap per conversation |
| `GRANT_TTL_MINUTES` | `15` | How long a verification stays valid |
| `PENDING_TTL_MINUTES` | `10` | How long a prepared change waits for the patient's yes; it also ends when the verification does |
| `SESSION_ATTEMPT_LIMIT` | `3` | Failed verifications before a session is refused |
| `GLOBAL_FAILURES_PER_MINUTE` | `10` | Failures per minute before verification is slowed for everyone |
| `EVAL_RUNS` | `5` | Repeats per scenario in the live evals (see docs/TESTING.md) |
| `RIVERBEND_VOICE_MODELS` | `~/.cache/riverbend/voice-models` | Where `make voice-models` puts the speech models and the voice worker reads them |
| `VOICE_SILENCE_MS` | `700` | How long a pause ends your spoken turn (automatic mode) |
| `VOICE_MIN_UTTERANCE_MS` | `500` | Speech shorter than this is ignored as a cough or click |
| `VOICE_VAD_THRESHOLD` | `0.65` | How sure the voice detector must be that a sound is speech (0.1 to 0.95); raise it in a noisy room |
| `VOICE_BARGE_IN_MS` | `700` | How long you must speak over the assistant before it lowers its volume to listen |
| `VOICE_PORT` | `8765` | Port of the voice page (`--port` overrides it) |

## How it is checked
The model proposes; deterministic code disposes. Booking, cancelling, rescheduling and confirming each take two steps (prepare, then commit), and the commit is refused in code unless the patient's next message is a clear yes. Emergencies and self-harm wording get 911 and 988 before the model sees the message. The API refuses double-booking, past or out-of-hours slots, type changes on reschedule and unverified changes whatever the agent says.

Conversation behaviour is tested with **cassettes**: the model replies from one real run of each scenario, replayed against the real agent, API and rules in CI. Each cassette stores the hash of the prompt and tools it was recorded with, so editing the tools, or the prompt, fails the suite; the guard is partial, because 18 cassettes were recorded one prompt revision before the final edit and an explicit manifest allows exactly that revision (see docs/TESTING.md). What was and was not measured live (one run of each scenario; no repeated-run statistics) is stated plainly in [docs/TESTING.md](docs/TESTING.md) and `test-results/live/`.

## Layout
| Path | What |
|---|---|
| `src/riverbend/domain/` | pure rules: slots, hours, DST, capacity, lifecycle, verification, yes-check, insurance matching |
| `src/riverbend/api/`, `src/riverbend/storage/` | FastAPI service over SQLite (SQLAlchemy, Alembic migration) |
| `src/riverbend/agent/` | orchestrator, tools, state, safety, model adapter, dates |
| `src/riverbend/prompts/` | the versioned system prompt (and its earlier revision) |
| `src/riverbend/evals/` | scenarios, cassettes, runner, reports, the offline demos |
| `src/riverbend/cli.py` | the terminal chat |
| `tests/` | one directory per test layer; `tests/evals/cassettes/` holds the recordings |
| `transcripts/` | readable conversations rendered from the recordings |
| `data/seed.json` | the clinic's facts, used as given |

## Documentation
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, tool design, risks and controls, trade-offs, known limitations, what is out of scope
- [docs/API.md](docs/API.md): routes, errors, time format
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md), [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md), [docs/CLARIFICATIONS.md](docs/CLARIFICATIONS.md)
- [docs/DEMO.md](docs/DEMO.md): the offline demos and a manual API checklist
- [docs/TESTING.md](docs/TESTING.md): layers, cassettes, what has been measured
- [transcripts/](transcripts/): ten sample conversations
- [ai-threads/](ai-threads/): the AI sessions used to build this
- [LICENSE](LICENSE) (GPL-3.0-or-later) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md): why, and the licences of what the voice feature uses
