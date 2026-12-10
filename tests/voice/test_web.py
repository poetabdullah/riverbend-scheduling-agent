"""The browser page asks for echo cancellation and sends the right audio (R-164).

The two scripts are also run under Node when it is installed (it is on the CI runners and on a
developer machine with a browser toolchain): a syntax check, and the capture worklet itself, fed a
48 kHz tone, to show it emits 16 kHz frames of 512 samples.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[2] / "src" / "riverbend" / "voice" / "web"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")

HARNESS = """
const fs = require("fs");
globalThis.sampleRate = Number(process.argv[2]);
const frames = [];
let Processor = null;
globalThis.AudioWorkletProcessor = class {
  constructor() { this.port = { postMessage: (b) => frames.push(new Int16Array(b)) }; }
};
globalThis.registerProcessor = (name, cls) => { Processor = cls; };
new Function(fs.readFileSync(process.argv[1], "utf8"))();
const node = new Processor();
const tone = 440;
for (let start = 0; start < sampleRate; start += 128) {
  const block = new Float32Array(128);
  for (let i = 0; i < 128; i++) {
    block[i] = 0.5 * Math.sin(2 * Math.PI * tone * (start + i) / sampleRate);
  }
  node.process([[block]]);
}
const flat = frames.flatMap((f) => Array.from(f));
let crossings = 0;
for (let i = 1; i < flat.length; i++) if (flat[i - 1] < 0 && flat[i] >= 0) crossings++;
const sizes = [...new Set(frames.map((f) => f.length))];
console.log(JSON.stringify({ frames: frames.length, sizes, peak: Math.max(...flat), crossings }));
"""


def read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def test_the_microphone_is_opened_with_echo_cancellation_noise_suppression_and_gain_control() -> (
    None
):
    script = read("app.js")
    request = re.search(r"getUserMedia\(\{\s*audio:\s*\{(?P<audio>[^}]*)\}", script)
    assert request is not None
    for setting in ("echoCancellation: true", "noiseSuppression: true", "autoGainControl: true"):
        assert setting in request["audio"]


def test_the_worklet_declares_16_khz_frames_of_512_samples_of_int16() -> None:
    worklet = read("capture-worklet.js")
    assert "const TARGET_RATE = 16000;" in worklet
    assert "const FRAME_SAMPLES = 512;" in worklet
    assert "new Int16Array(FRAME_SAMPLES)" in worklet


def test_the_page_offers_both_turn_modes_and_a_talk_button() -> None:
    page = read("index.html")
    assert 'value="auto" checked' in page
    assert 'value="ptt"' in page
    assert 'id="talk"' in page


def test_the_page_loads_nothing_from_outside_and_has_no_inline_script() -> None:
    page = read("index.html")
    assert "http://" not in page.replace("http://localhost", "")
    assert "https://" not in page
    assert "<script>" not in page
    assert "onclick" not in page


def test_the_page_connects_only_to_its_own_host() -> None:
    assert "ws://${location.host}/ws" in read("app.js")


def test_push_to_talk_is_released_when_the_window_loses_focus() -> None:
    script = read("app.js")
    assert 'addEventListener("blur"' in script
    assert "visibilitychange" in script


@needs_node
@pytest.mark.parametrize("script", ["app.js", "capture-worklet.js", "failures.js"])
def test_the_scripts_are_valid_javascript(script: str) -> None:
    assert NODE is not None
    flag = ["--input-type=module"] if script == "app.js" else []
    result = subprocess.run(
        [NODE, *flag, "--check", str(WEB / script)]
        if not flag
        else [NODE, "--check", str(WEB / script)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@needs_node
@pytest.mark.parametrize("input_rate", [48_000, 44_100, 16_000])
def test_the_worklet_turns_a_tone_into_16_khz_frames_of_512_samples(input_rate: int) -> None:
    assert NODE is not None
    result = subprocess.run(
        [NODE, "-e", HARNESS, str(WEB / "capture-worklet.js"), str(input_rate)],
        capture_output=True,
        text=True,
        check=True,
    )
    seen = json.loads(result.stdout)
    assert seen["sizes"] == [512]
    assert abs(seen["frames"] - 16_000 // 512) <= 1  # one second of audio
    assert 0.45 * 32767 < seen["peak"] < 0.55 * 32767  # a 0.5-amplitude tone stays near half scale
    assert abs(seen["crossings"] - 440) <= 6  # the pitch survives the downsampling


def test_the_page_obeys_the_servers_duck_unduck_and_stop_and_reports_playback_progress() -> None:
    script = read("app.js")
    for message in ('case "duck"', 'case "unduck"', 'case "stop"', 'case "segment"'):
        assert message in script
    assert 'type: "progress"' in script
    assert "playback.stop()" in script
    assert 'import { Playback } from "/playback.js"' in script


def test_every_script_the_page_imports_is_served_by_the_voice_server() -> None:
    served = (WEB.parent / "server.py").read_text(encoding="utf-8")
    for name in re.findall(r'from "/([\w.-]+\.js)"', read("app.js")):
        assert f'"/{name}"' in served, name
        assert (WEB / name).is_file(), name
