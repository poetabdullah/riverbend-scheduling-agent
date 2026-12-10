"""What the page does when a call fails, run under Node with a stub DOM and WebSocket (A-51).

This runs the real `app.js` against fakes of the browser objects it uses (document, WebSocket,
AudioContext, getUserMedia). It is not a browser: it proves the page's own logic, not what Chrome
does with a refused permission, a dropped network or a real sound card (docs/VOICE.md).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

WEB = Path(__file__).resolve().parents[2] / "src" / "riverbend" / "voice" / "web"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")

HARNESS = """
import fs from "node:fs";
import path from "node:path";
const dir = process.argv[1];
const outcome = {};

class Element {
  constructor(id) {
    this.id = id; this.textContent = ""; this.disabled = false; this.children = [];
    this.handlers = {}; this.rows = []; this.className = "";
    const names = new Set();
    this.classList = {
      add: (n) => names.add(n), remove: (n) => names.delete(n),
      contains: (n) => names.has(n), toggle: (n, on) => (on ? names.add(n) : names.delete(n)),
    };
  }
  addEventListener(type, fn) { this.handlers[type] = fn; }
  appendChild(child) { this.children.push(child); }
  querySelector() { return new Element("tbody"); }
  scrollIntoView() {}
}
class FakeSocket {
  static OPEN = 1;
  static made = [];
  constructor(url) {
    this.url = url; this.readyState = 0; this.sent = [];
    FakeSocket.made.push(this);
  }
  send(data) { this.sent.push(data); }
  close() { this.readyState = 3; }
}
class FakeContext {
  static made = [];
  constructor() {
    this.currentTime = 0; this.destination = {}; this.pieces = []; this.closed = false;
    this.audioWorklet = {
      addModule: async () => { if (FakeContext.workletFails) throw new Error("x"); },
    };
    FakeContext.made.push(this);
  }
  createMediaStreamSource() { return { connect() {} }; }
  createGain() { return { gain: { value: 1 }, connect() {} }; }
  createBuffer(channels, length, rate) {
    return { duration: length / rate, getChannelData() { return new Float32Array(length); } };
  }
  createBufferSource() {
    const piece = { stopped: false, connect() {}, start() {}, stop() { piece.stopped = true; } };
    this.pieces.push(piece);
    return piece;
  }
  close() { this.closed = true; return Promise.resolve(); }
}
class FakeWorkletNode { constructor() { this.port = {}; } }

let elements, track, microphone;
const log = () => elements.log.children.map((c) => [c.className, c.textContent]);
const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

function fresh(getUserMedia) {
  elements = {};
  FakeSocket.made = []; FakeContext.made = []; FakeContext.workletFails = false;
  track = { stopped: 0, stop() { track.stopped += 1; } };
  microphone = { getTracks: () => [track] };
  globalThis.document = {
    getElementById: (id) => {
      elements[id] ??= new Element(id);
      if (id === "call" && !elements[id].textContent) elements[id].textContent = "Start call";
      return elements[id];
    },
    querySelectorAll: () => [],
    addEventListener() {},
    createElement: () => new Element("li"),
    hidden: false,
  };
  globalThis.window = { addEventListener() {} };
  globalThis.location = { host: "localhost:8765" };
  globalThis.WebSocket = FakeSocket;
  globalThis.AudioContext = FakeContext;
  globalThis.AudioWorkletNode = FakeWorkletNode;
  Object.defineProperty(globalThis, "navigator", {
    value: { mediaDevices: getUserMedia === null ? undefined : { getUserMedia } },
    configurable: true,
  });
}

// app.js imports its siblings by absolute URL path; Node needs relative ones, so run a copy.
const copy = fs.mkdtempSync(path.join(process.argv[2], "page-"));
for (const name of ["app.js", "playback.js", "failures.js"]) {
  const text = fs.readFileSync(path.join(dir, name), "utf8").replaceAll('from "/', 'from "./');
  fs.writeFileSync(path.join(copy, name), text);
}
let loads = 0;
async function start(getUserMedia) {
  fresh(getUserMedia);
  await import(`file://${copy}/app.js?run=${loads++}`);
  elements.call.handlers.click();
  await tick(); await tick();
}
const pcm = (seconds) => new Int16Array(24000 * seconds).buffer;
const status = () => elements.status.textContent;
const server = (message) => FakeSocket.made[0].onmessage({ data: JSON.stringify(message) });
const state = () => ({
  status: status(), button: elements.call.textContent, enabled: !elements.call.disabled,
  sockets: FakeSocket.made.length, tracks: track.stopped,
});
const refuse = (name) => async () => {
  const problem = new Error("internal detail"); problem.name = name; throw problem;
};
const granted = async () => microphone;

// 1. the microphone is refused, missing, busy, or the browser has no microphone API
for (const [key, getUserMedia] of Object.entries({
  refused: refuse("NotAllowedError"), missing: refuse("NotFoundError"),
  busy: refuse("NotReadableError"), odd: refuse("TypeError"), noApi: null,
})) {
  await start(getUserMedia);
  outcome[key] = state();
}

// 2. the audio worklet cannot be loaded: the microphone is released and the button works again
fresh(granted); FakeContext.workletFails = true;
await import(`file://${copy}/app.js?run=${loads++}`);
elements.call.handlers.click(); await tick(); await tick();
outcome.worklet = { ...state(), contextClosed: FakeContext.made[0].closed };

// 3. the connection drops mid-call: sound, microphone, context and socket are all stopped
await start(granted);
{
  const socket = FakeSocket.made[0]; socket.readyState = 1;
  server({ type: "ready", sample_rate: 24000 });
  server({ type: "state", state: "speaking" });
  server({ type: "segment", id: 1 });
  socket.onmessage({ data: pcm(2) });
  const piece = FakeContext.made[0].pieces[0];
  socket.readyState = 3; socket.onclose();
  outcome.dropped = { ...state(), piece: piece.stopped, contextClosed: FakeContext.made[0].closed,
                      talk: elements.talk.disabled };
  socket.onclose(); socket.onerror();   // the browser also reports the error and the close
  outcome.droppedOnce = state().tracks;
  elements.call.handlers.click(); await tick(); await tick();   // and Start call works again
  outcome.restarted = { sockets: FakeSocket.made.length, button: elements.call.textContent };
}

// 4. an error event comes first, then the close
await start(granted);
server({ type: "ready", sample_rate: 24000 });
FakeSocket.made[0].onerror();
outcome.errored = state();

// 5. the server cannot be reached at all: closed before it said ready
await start(granted);
FakeSocket.made[0].onclose();
outcome.unreachable = state();

// 6. the server ends the call and says why: its message stays and the page does not claim a drop
await start(granted);
server({ type: "ready", sample_rate: 24000 });
server({ type: "error", code: "ended", message: "Something went wrong on our side." });
FakeSocket.made[0].onclose();
outcome.endedByServer = { ...state(), log: log() };

// 7. the patient hangs up
await start(granted);
FakeSocket.made[0].readyState = 1;
server({ type: "ready", sample_rate: 24000 });
elements.call.handlers.click();
FakeSocket.made[0].onclose();
outcome.hungUp = { ...state(), sent: FakeSocket.made[0].sent };

// 8. a reply that could not be spoken: its text stays, a notice follows, the call goes on
await start(granted);
{
  const socket = FakeSocket.made[0]; socket.readyState = 1;
  server({ type: "ready", sample_rate: 24000 });
  server({ type: "reply", text: "Booked. Your code is ABCD." });
  server({ type: "error", code: "tts_failed", message: "That reply could not be spoken." });
  server({ type: "state", state: "listening" });
  outcome.unspoken = { ...state(), log: log(), closed: socket.readyState === 3 };
}
console.log(JSON.stringify(outcome));
process.exit(0); // a call that is still open keeps its progress timer running
"""


@pytest.fixture(scope="module")
def seen(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    assert NODE is not None
    scratch = tmp_path_factory.mktemp("page")
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", HARNESS, str(WEB), str(scratch)],
        capture_output=True,
        text=True,
        check=True,
    )
    return dict(json.loads(result.stdout))


@pytest.mark.parametrize(
    ("case", "words"),
    [
        ("refused", ["blocked", "Allow", "Start call", "voice only"]),
        ("missing", ["No microphone was found", "Connect", "voice only"]),
        ("busy", ["another program", "Start call"]),
        ("odd", ["could not be opened", "Start call"]),
        ("noApi", ["could not be opened", "Start call"]),
    ],
)
def test_a_microphone_that_cannot_be_opened_is_explained_and_nothing_is_left_open(
    seen: dict[str, Any], case: str, words: list[str]
) -> None:
    page = seen[case]
    status = str(page["status"])
    assert all(word in status for word in words), status
    assert "internal detail" not in status
    assert "Error" not in status
    assert page["button"] == "Start call"
    assert page["enabled"] is True
    assert page["sockets"] == 0  # no WebSocket was opened, so none is half-open


def test_a_call_that_cannot_be_set_up_releases_the_microphone_and_the_button_works_again(
    seen: dict[str, Any],
) -> None:
    page = seen["worklet"]
    assert "could not be set up" in str(page["status"])
    assert (page["tracks"], page["contextClosed"], page["enabled"]) == (1, True, True)
    assert page["sockets"] == 0


def test_a_dropped_connection_stops_sound_and_microphone_and_says_so(
    seen: dict[str, Any],
) -> None:
    page = seen["dropped"]
    assert "connection to the assistant was lost" in str(page["status"])
    assert "Start call" in str(page["status"])
    assert page["piece"] is True  # the audio still playing was stopped
    assert (page["tracks"], page["contextClosed"]) == (1, True)
    assert (page["button"], page["enabled"], page["talk"]) == ("Start call", True, True)


def test_the_close_that_follows_an_error_is_not_handled_twice_and_a_new_call_can_start(
    seen: dict[str, Any],
) -> None:
    assert seen["droppedOnce"] == 1
    assert seen["restarted"] == {"sockets": 2, "button": "Hang up"}
    assert "lost" in str(seen["errored"]["status"])


def test_a_server_that_cannot_be_reached_is_not_reported_as_a_lost_call(
    seen: dict[str, Any],
) -> None:
    assert "could not be reached" in str(seen["unreachable"]["status"])


def test_a_call_the_server_ended_keeps_its_message_and_is_not_called_a_drop(
    seen: dict[str, Any],
) -> None:
    page = seen["endedByServer"]
    assert str(page["status"]).startswith("Call ended.")
    assert page["log"] == [["error", "Something went wrong on our side."]]


def test_hanging_up_says_the_call_ended_and_tells_the_server(
    seen: dict[str, Any],
) -> None:
    page = seen["hungUp"]
    assert str(page["status"]).startswith("Call ended.")
    sent = page["sent"]
    assert isinstance(sent, list)
    assert json.loads(sent[0]) == {"type": "hangup"}


def test_a_reply_that_could_not_be_spoken_stays_on_the_page_with_a_notice_and_the_call_goes_on(
    seen: dict[str, Any],
) -> None:
    page = seen["unspoken"]
    assert page["log"] == [
        ["agent", "Booked. Your code is ABCD."],
        ["error", "That reply could not be spoken."],
    ]
    assert page["closed"] is False
    assert page["button"] == "Hang up"
    assert page["status"] == "Listening..."
