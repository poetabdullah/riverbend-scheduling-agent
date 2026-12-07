# Demo

Two offline demos. Neither calls a model or needs a key or credit.

## 1. Watch the agent: `make demo`

Replays every recorded scenario in the terminal, one after another, pausing for Enter. For each it prints what the scenario proves (with its requirement IDs), then every turn: the patient's words, the tool calls with their key arguments and a short result, and the agent's reply. At the end it lists the appointments left in the database.

```
make demo                    # all 24 scenarios (Ctrl-D stops)
make demo S=type_change_reschedule   # one scenario; S is a scenario name
```

The patient lines and agent replies are recorded from real runs. The agent loop, the tools, the API, the rules and the database run live in your terminal. The API hands out the confirmation codes and handoff references the recorded replies quote, so a tool result and the reply that repeats it show the same value.

## 2. Try the API by hand: `make demo-api`

```
make demo-api                # then open http://127.0.0.1:8000/docs
make demo-api PORT=8001      # if 8000 is taken
```

This starts the real API with an empty database (`data/demo.db`, recreated every run, not committed) and a **clock frozen at Monday 7 December 2026, 07:00 clinic time**, so the results below repeat exactly. Stop it with Ctrl-C; starting it again resets everything.

On the docs page, open a route, click **Try it out**, fill the boxes, click **Execute**, and read the **Server response**. Routes that book, verify or change an appointment have an `X-Session-Id` box: use the session shown in each step. A session id is just a name of 8 to 100 letters, digits, `_` or `-`.

Copy values from earlier responses where a step says so (the confirmation `code` in step 3 and the appointment `id` in step 6). They are random, so yours will differ from any you may have seen.

| # | Do this | Expect |
|---|---|---|
| 1 | `GET /appointment-types` → Execute. | 200. Four types: New Patient Visit (60), Follow-up Visit (30), Annual Physical (45), Lab Work (15). |
| 2 | `GET /availability` with `type` = `follow-up`, `from` = `2026-12-08`, `to` = `2026-12-08`, `limit` = `3`. | 200. Three slots starting `2026-12-08T08:00:00-07:00`, 8:15 and 8:30, each 30 minutes long, described as "Tuesday 8 December at 8:00 AM MST". `has_more` is true. |
| 3 | `POST /appointments`, `X-Session-Id` = `demo-session-0001`, leave `dry_run` false, body: `{"type":"follow-up","start":"2026-12-08T09:00:00-07:00","name":"Jordan Smith","date_of_birth":"1985-03-04"}` | 200. `appointment.status` is `booked`, and a full `code` (8 characters, no hyphen, for example `9HJ12EAS`) appears **only here**. **Copy the code.** No date of birth is returned. |
| 4 | `POST /appointments` again with `X-Session-Id` = `demo-session-0002` and the same `start`, body: `{"type":"follow-up","start":"2026-12-08T09:00:00-07:00","name":"Sam Lee","date_of_birth":"1990-06-01"}` | **409** `slot_unavailable`, "slot is full". Nothing was booked. |
| 5 | `POST /appointments`, `X-Session-Id` = `demo-session-0002`, body with `"start":"2026-12-08T19:00:00-07:00"` (Tuesday closes at 5:00 PM; `GET /clinic-info` lists the hours). | **422** `outside_office_hours`. |
| 6 | `POST /appointment-lookup`, `X-Session-Id` = `demo-session-0003`, body: `{"code":"<the code from step 3>"}` | 200. One appointment, `code_hint` is the last four characters of the code, and `grant_expires_at` is `2026-12-07T07:15:00-07:00` (15 minutes later, in the clinic's zone). **Copy the appointment `id`.** |
| 7 | `PATCH /appointments/{id}` (paste the id), `X-Session-Id` = `demo-session-0003`, body: `{"start":"2026-12-08T10:00:00-07:00","type":"annual-physical"}` | **409** `type_change_not_allowed`; `next_step` says to cancel and book instead. The appointment is unchanged. |
| 8 | Same route and session, body: `{"start":"2026-12-08T10:00:00-07:00","type":"follow-up"}` | 200. The summary reads "Move your Follow-up Visit from Tuesday 8 December at 9:00 AM MST to Tuesday 8 December at 10:00 AM MST." and `appointment.start` is `2026-12-08T10:00:00-07:00`. |
| 9 | Verification limit. `POST /appointment-lookup` with `X-Session-Id` = `demo-session-0009` three times, with `{"name":"Jordan Smith","date_of_birth":"1985-03-05"}`, then `…-06`, then `…-07`. | Each is **404** `not_found`, "No matching appointment was found." (the same answer a missing record would get). |
| 9b | Fourth try in session `demo-session-0009` with the **right** details: `{"name":"Jordan Smith","date_of_birth":"1985-03-04"}` | **429** `session_blocked`. The session is blocked. |
| 9c | Same right details with a **different** session, `demo-session-0010`. | 200. The appointment is returned: the record was never locked, only that session. |
| 10 | `DELETE /appointments/{id}`, `X-Session-Id` = `demo-session-0010`. | 200, `appointment.status` is `cancelled`. Run it again: **409** `invalid_transition` ("cannot cancel an appointment that is cancelled"). `GET /appointments/{id}` still returns the record, as `cancelled`. Booking 10:00 AM again for someone else now succeeds, because the slot was freed. |
| 11 | `GET /insurance` with `plan` = `Aetna`, then `plan` = `Tricare`. | `Aetna`: `"result":"accepted"`. `Tricare`: `"result":"not_listed"` (it is not in the seed's accepted-plans list), with the note that a plan not on the list is not accepted. |

Steps 4, 5, 7 and 9 to 9b are the refusals: each is enforced by the API, not by the agent, so the agent cannot talk its way past them (R-14, R-16, R-18, R-37, R-38).
