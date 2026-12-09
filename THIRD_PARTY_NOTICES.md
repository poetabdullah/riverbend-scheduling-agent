# Third-party code and models

This repository has no licence file yet: that is the owner's decision. Until one is added, nothing here grants a right to copy or reuse it. What follows is what the voice feature depends on. **The licences below are as the projects state them; they have not been checked by a lawyer, and the models marked "not read" were taken from memory of their model cards: check them before redistributing anything.**

| Component | Used for | Licence | How it is used here |
|---|---|---|---|
| espeak-ng (the library inside the `espeakng-loader` wheel, pinned 0.2.4) | Phonemes for names, plurals and any word the speech lexicon lacks (A-42) | GPL-3.0-or-later | Loaded at run time and called in-process through `ctypes` (`src/riverbend/voice/worker/espeak.py`). It is not copied into this repository. **Because it is called in-process, shipping a build of this project that includes it would need the GPL's obligations to be met; decide this before choosing a licence for the repository.** |
| misaki (hexgrad) | The table that converts espeak-ng's phonemes to the Kokoro model's symbols is a short re-statement of misaki's | MIT | Attributed in the docstring of `src/riverbend/voice/worker/phonemes.py`. Copyright line: misaki, hexgrad (see the project's `LICENSE`). |
| sherpa-onnx | Runs voice activity detection, speech recognition and synthesis | Apache-2.0 (not read) | A dependency, installed from PyPI. |
| Kokoro v1.0 (multi-lang) | Text to speech model and its lexicon | Apache-2.0 (not read) | Downloaded by `make voice-models`; not in the repository. |
| NVIDIA Parakeet TDT 0.6B v2 | Speech recognition model | CC-BY-4.0 (not read) | Downloaded by `make voice-models`; not in the repository. |
| Silero VAD | Voice activity detection model | MIT (not read) | Downloaded by `make voice-models`; not in the repository. |

Model files are pinned by SHA-256 in `scripts/voice_models.json` and are never committed.
