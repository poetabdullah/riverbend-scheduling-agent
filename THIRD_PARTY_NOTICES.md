# Third-party code and models

This repository is licensed GPL-3.0-or-later (see `LICENSE`; the owner's decision, recorded in A-42). The main reason is espeak-ng, which is GPL-3.0-or-later and is called in-process for pronunciation; the other components below are Apache-2.0, MIT or CC-BY-4.0 data and can be combined with GPL-3.0 code. **The licences below are as the projects state them and have not been checked by a lawyer; the entries marked "not read" were taken from memory of their pages, and the licences of the other Python dependencies in `uv.lock` were not audited here. Check before redistributing anything.**

| Component | Used for | Licence | How it is used here |
|---|---|---|---|
| espeak-ng (the library inside the `espeakng-loader` wheel, pinned 0.2.4) | Phonemes for names, plurals and any word the speech lexicon lacks (A-42) | GPL-3.0-or-later | Loaded at run time and called in-process through `ctypes` (`src/riverbend/voice/worker/espeak.py`). It is not copied into this repository. Because it is called in-process, a build of this project that includes it is a combined work, which is why the repository itself is GPL-3.0-or-later. |
| misaki (hexgrad) | The table that converts espeak-ng's phonemes to the Kokoro model's symbols is a short re-statement of misaki's | MIT | Attributed in the docstring of `src/riverbend/voice/worker/phonemes.py`. Copyright line: misaki, hexgrad (see the project's `LICENSE`). |
| sherpa-onnx | Runs voice activity detection, speech recognition and synthesis | Apache-2.0 (not read) | A dependency, installed from PyPI. |
| Kokoro v1.0 (multi-lang) | Text to speech model and its lexicon | Apache-2.0 (not read) | Downloaded by `make voice-models`; not in the repository. |
| NVIDIA Parakeet TDT 0.6B v2 | Speech recognition model | CC-BY-4.0 (not read) | Downloaded by `make voice-models`; not in the repository. |
| Silero VAD | Voice activity detection model | MIT (not read) | Downloaded by `make voice-models`; not in the repository. |

Model files are pinned by SHA-256 in `scripts/voice_models.json` and are never committed.
