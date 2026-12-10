"""The page's playback controller, run under Node with a stub audio context (A-43, R-200).

It checks what the server relies on: that progress is reported per segment as the audio plays, that
ducking lowers and restores the gain, that a stop silences everything and returns what had played,
and that "playback done" is sent only once the reply is complete and its audio has ended.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PLAYBACK = (
    Path(__file__).resolve().parents[2] / "src" / "riverbend" / "voice" / "web" / "playback.js"
)
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")

HARNESS = """
import { Playback } from "file://%s";
const log = [];
function context() {
  const ctx = {
    currentTime: 0,
    destination: {},
    created: [],
    gains: [],
    createGain() { const g = { gain: { value: 1 }, connect() {} }; ctx.gains.push(g); return g; },
    createBuffer(channels, length, rate) {
      return { duration: length / rate, getChannelData() { return new Float32Array(length); } };
    },
    createBufferSource() {
      const s = { buffer: null, started: null, stopped: false, onended: null,
                  connect() {}, start(t) { s.started = t; }, stop() { s.stopped = true; } };
      ctx.created.push(s);
      return s;
    },
  };
  return ctx;
}
const pcm = (seconds) => new Int16Array(24000 * seconds).buffer;
const out = {};

{ // progress per segment while two sentences play one after the other
  const ctx = context(); const p = new Playback(ctx, 24000, () => {});
  p.begin(1); p.add(pcm(1)); p.begin(2); p.add(pcm(2));
  const at = (t) => { ctx.currentTime = t; return p.positions(); };
  out.start = at(0); out.mid = at(0.52); out.second = at(1.52); out.end = at(9);
}
{ // ducking
  const ctx = context(); const p = new Playback(ctx, 24000, () => {});
  p.duck(); const ducked = ctx.gains[0].gain.value; p.unduck();
  out.gain = { ducked, restored: ctx.gains[0].gain.value };
}
{ // a stop silences every piece, returns what had played, and the next reply starts afresh
  const ctx = context(); const p = new Playback(ctx, 24000, () => { out.drainedAfterStop = true; });
  p.begin(1); p.add(pcm(1)); p.begin(2); p.add(pcm(1));
  ctx.currentTime = 1.22;
  const played = p.stop();
  out.stopped = { played, allStopped: ctx.created.every((s) => s.stopped), playing: p.playing };
  p.markDone(); // the old reply's end must not fire anything
  ctx.currentTime = 5; p.begin(7); p.add(pcm(1));
  out.after = { startsAt: ctx.created.at(-1).started, positions: p.positions() };
}
{ // playback is done only when the reply is complete AND its audio has ended
  const ctx = context(); let done = 0; const p = new Playback(ctx, 24000, () => { done += 1; });
  p.begin(1); p.add(pcm(1));
  const piece = ctx.created[0];
  ctx.currentTime = 2; piece.onended();           // the audio ended, but the reply is not complete
  const beforeComplete = done;
  p.markDone();                                    // complete and already ended: done now
  const afterComplete = done;
  p.begin(2); p.add(pcm(1));                       // a second reply
  p.markDone();                                    // complete but its audio has not ended yet
  const early = done;
  ctx.currentTime = 4; ctx.created.at(-1).onended();
  out.drain = { beforeComplete, afterComplete, early, final: done };
}
{ // audio that arrives before any segment is named is ignored
  const ctx = context(); const p = new Playback(ctx, 24000, () => {});
  p.add(pcm(1)); out.orphan = ctx.created.length;
}
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def seen() -> dict[str, object]:
    assert NODE is not None
    script = HARNESS % PLAYBACK
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    return dict(json.loads(result.stdout))


def test_progress_is_reported_per_segment_as_the_audio_plays(seen: dict[str, object]) -> None:
    assert seen["start"] == [{"id": 1, "played_ms": 0}, {"id": 2, "played_ms": 0}]
    assert seen["mid"] == [{"id": 1, "played_ms": 500}, {"id": 2, "played_ms": 0}]
    assert seen["second"] == [{"id": 1, "played_ms": 1000}, {"id": 2, "played_ms": 500}]
    assert seen["end"] == [{"id": 1, "played_ms": 1000}, {"id": 2, "played_ms": 2000}]


def test_ducking_lowers_the_volume_and_unducking_restores_it(seen: dict[str, object]) -> None:
    assert seen["gain"] == {"ducked": 0.15, "restored": 1}


def test_a_stop_silences_every_piece_and_returns_what_had_played(seen: dict[str, object]) -> None:
    stopped = seen["stopped"]
    assert isinstance(stopped, dict)
    assert stopped["played"] == [{"id": 1, "played_ms": 1000}, {"id": 2, "played_ms": 200}]
    assert stopped["allStopped"] is True
    assert stopped["playing"] is False
    assert "drainedAfterStop" not in seen


def test_after_a_stop_the_next_reply_starts_afresh(seen: dict[str, object]) -> None:
    after = seen["after"]
    assert isinstance(after, dict)
    assert after["startsAt"] == pytest.approx(5.02)
    assert after["positions"] == [{"id": 7, "played_ms": 0}]


def test_playback_is_done_only_when_the_reply_is_complete_and_its_audio_has_ended(
    seen: dict[str, object],
) -> None:
    assert seen["drain"] == {"beforeComplete": 0, "afterComplete": 1, "early": 1, "final": 2}


def test_audio_before_a_segment_is_named_is_ignored(seen: dict[str, object]) -> None:
    assert seen["orphan"] == 0


def test_a_timing_that_was_not_measured_is_shown_as_a_dash_not_undefined() -> None:
    assert NODE is not None
    script = (
        f'import {{ formatMs }} from "file://{PLAYBACK}";'
        "console.log(JSON.stringify([formatMs(1500), formatMs(0), formatMs(undefined),"
        " formatMs(null), formatMs(NaN)]));"
    )
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    assert json.loads(result.stdout) == ["1500 ms", "0 ms", "\u2014", "\u2014", "\u2014"]
