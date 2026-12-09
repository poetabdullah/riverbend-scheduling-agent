"""The browser page asks for echo cancellation and sends the right audio (R-164)."""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "src" / "riverbend" / "voice" / "web"


def read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def test_the_microphone_is_opened_with_echo_cancellation_noise_suppression_and_gain_control() -> (
    None
):
    script = read("app.js")
    assert "getUserMedia" in script
    for setting in ("echoCancellation: true", "noiseSuppression: true", "autoGainControl: true"):
        assert setting in script


def test_the_worklet_sends_16_khz_frames_of_512_samples() -> None:
    worklet = read("capture-worklet.js")
    assert "TARGET_RATE = 16000" in worklet
    assert "FRAME_SAMPLES = 512" in worklet
    assert "Int16Array" in worklet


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
