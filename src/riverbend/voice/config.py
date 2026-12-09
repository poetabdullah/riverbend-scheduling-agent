"""Voice settings from the environment (names are in `.env.example`; `load_env` has run)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from riverbend.voice.turns import TurnConfig

DEFAULT_PORT = 8765


def default_models_dir() -> Path:
    return Path.home() / ".cache" / "riverbend" / "voice-models"


def _whole_number(environ: Mapping[str, str], name: str, default: int, minimum: int) -> int:
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    if not raw.isdigit() or int(raw) < minimum:
        raise ValueError(f"{name} must be a whole number, at least {minimum}")
    return int(raw)


@dataclass(frozen=True)
class VoiceSettings:
    models_dir: Path
    turns: TurnConfig
    port: int

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> VoiceSettings:
        defaults = TurnConfig()
        models = environ.get("RIVERBEND_VOICE_MODELS", "").strip()
        return cls(
            models_dir=Path(models) if models else default_models_dir(),
            turns=TurnConfig(
                silence_ms=_whole_number(environ, "VOICE_SILENCE_MS", defaults.silence_ms, 100),
                min_utterance_ms=_whole_number(
                    environ, "VOICE_MIN_UTTERANCE_MS", defaults.min_utterance_ms, 50
                ),
                barge_in_ms=_whole_number(environ, "VOICE_BARGE_IN_MS", defaults.barge_in_ms, 50),
            ),
            port=_whole_number(environ, "VOICE_PORT", DEFAULT_PORT, 1024),
        )
