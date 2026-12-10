"""Compare speech recognisers on synthetic speech with added noise (report only; no model calls).

`uv run python scripts/voice_stt_eval.py FOLDER [FOLDER ...]` loads each Parakeet folder (one with
encoder, decoder, joiner and tokens files, the layout `make voice-models` installs), recognises the
same clips and prints word error rate and recognition time per noise level. The clips are made by
our own synthesizer: several voices, six sentences, white noise added at fixed signal-to-noise
levels with a fixed seed. Synthetic speech is cleaner than a person's, so the table ranks the
models against each other; it does not say how well any of them hears a real caller.
"""

from __future__ import annotations

import re
import statistics
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SENTENCES = (
    "I would like to book a follow up visit next week.",
    "My name is Jordan Smith and I was born on March fourth nineteen eighty five.",
    "Yes, please go ahead.",
    "Could I move that to Wednesday afternoon?",
    "Do you take Aetna insurance?",
    "Where do I park when I come in?",
)
SPEAKERS = (3, 8, 11, 16)  # four of Kokoro's voices
SNR_LEVELS = (30, 10, 0, -5)  # dB; 30 is effectively clean
SEED = 20261210


def words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]", "", text.lower().replace("-", " ")).split()


def wer(reference: str, heard: str) -> float:
    """Word error rate: edits per reference word."""
    ref, hyp = words(reference), words(heard)
    if not ref:
        return 0.0 if not hyp else 1.0
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        previous, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (r != h))
    return row[-1] / len(ref)


def table(rows: dict[str, dict[int, tuple[float, float]]]) -> list[str]:
    """Markdown: one row per model, WER and mean time per noise level."""
    head = "| Model | " + " | ".join(f"{s} dB" for s in SNR_LEVELS) + " | Mean time |"
    out = [head, "|---|" + "---|" * (len(SNR_LEVELS) + 1)]
    for name, by_level in rows.items():
        cells = [f"{by_level[s][0] * 100:.1f}% WER" for s in SNR_LEVELS]
        mean_ms = statistics.mean(by_level[s][1] for s in SNR_LEVELS)
        out.append(f"| {name} | " + " | ".join(cells) + f" | {mean_ms:.0f} ms |")
    return out


def recogniser(folder: Path) -> Any:  # pragma: no cover - needs the models
    import sherpa_onnx

    def find(stem: str) -> str:
        return str(sorted(folder.glob(f"{stem}*.onnx"))[0])

    return sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=find("encoder"),
        decoder=find("decoder"),
        joiner=find("joiner"),
        tokens=str(folder / "tokens.txt"),
        model_type="nemo_transducer",
        num_threads=2,
    )


def main(argv: Sequence[str] | None = None) -> int:  # pragma: no cover - needs the models
    import numpy as np
    import sherpa_onnx

    from riverbend.voice.config import default_models_dir
    from riverbend.voice.turns import SAMPLE_RATE
    from riverbend.voice.worker.engines import ModelPaths, SherpaKokoro, _floats

    folders = [Path(arg) for arg in (argv if argv is not None else sys.argv[1:])]
    if not folders:
        print("usage: voice_stt_eval.py FOLDER [FOLDER ...]")
        return 2
    tts = SherpaKokoro(ModelPaths(default_models_dir()))
    rng = np.random.default_rng(SEED)

    def speak(text: str, speaker: int) -> np.ndarray:
        config = sherpa_onnx.GenerationConfig()
        config.sid, config.speed = speaker, 1.0
        config.phoneme_codepoints = [
            [ord(c) for c in chunk] for chunk in tts.phonemizer.chunks(text)
        ]
        samples = np.asarray(tts._tts.generate("", config).samples, dtype=np.float32)
        positions = np.linspace(0, len(samples) - 1, len(samples) * 2 // 3)  # 24 kHz to 16 kHz
        return np.interp(positions, np.arange(len(samples)), samples)

    clips = []
    for speaker in SPEAKERS:
        for sentence in SENTENCES:
            clean = speak(sentence, speaker)
            for snr in SNR_LEVELS:
                noise = rng.normal(0, 1, len(clean))
                noise *= np.sqrt(np.mean(clean**2) / 10 ** (snr / 10)) / noise.std()
                clips.append((sentence, snr, np.clip(clean + noise, -1, 1).astype(np.float32)))
    rows: dict[str, dict[int, tuple[float, float]]] = {}
    for folder in folders:
        engine = recogniser(folder)
        scores: dict[int, list[tuple[float, float]]] = {s: [] for s in SNR_LEVELS}
        for sentence, snr, audio in clips:
            started = time.perf_counter()
            stream = engine.create_stream()
            stream.accept_waveform(SAMPLE_RATE, _floats((audio * 32767).astype("<i2").tobytes()))
            engine.decode_stream(stream)
            scores[snr].append(
                (wer(sentence, str(stream.result.text)), (time.perf_counter() - started) * 1000)
            )
        rows[folder.name] = {
            s: (statistics.mean(w for w, _ in v), statistics.mean(t for _, t in v))
            for s, v in scores.items()
        }
        print(f"{folder.name}: done", flush=True)
    print(f"{len(clips) // len(SNR_LEVELS)} clips x {len(SNR_LEVELS)} noise levels per model")
    print("\n".join(table(rows)))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
