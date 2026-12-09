"""A thin ctypes wrapper over espeak-ng's text-to-phonemes call (A-42).

The speech engine's pronunciation lexicon lacks names and many plurals; espeak-ng can say any
English word as phonemes. `espeakng-loader` ships the library and its data for every platform we
run on (including an Intel Mac, with no PyTorch and no spaCy), so this file calls it directly
instead of pulling in `phonemizer` and its dependencies. espeak-ng is licensed GPL-3.0; it is
loaded at run time and not copied into this repository.

The library keeps global state and is not thread-safe: use one instance from one thread (the
worker's synthesis thread).
"""

from __future__ import annotations

import ctypes
from typing import Final

_AUDIO_OUTPUT_SYNCHRONOUS: Final = 2  # no audio device is opened
_CHARS_UTF8: Final = 1
_IPA: Final = 0x02
_TIE: Final = 0x01 << 7
_TIE_CHARACTER: Final = "͡"  # a combining double inverted breve joins the parts of a diphthong
_MAX_CLAUSES: Final = 64  # a single word never needs more; a guard against a loop


class EspeakUnavailable(RuntimeError):
    """The espeak-ng library could not be loaded or started."""


class Espeak:
    """English (US) words to IPA phonemes with stress marks and ties, as espeak-ng writes them."""

    def __init__(self, library_path: str, data_path: str, voice: str = "en-us") -> None:
        try:
            self._lib = ctypes.cdll.LoadLibrary(library_path)
        except OSError as problem:
            raise EspeakUnavailable(
                f"cannot load espeak-ng from {library_path}: {problem}"
            ) from problem
        self._lib.espeak_Initialize.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
        ]
        self._lib.espeak_Initialize.restype = ctypes.c_int
        self._lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
        self._lib.espeak_SetVoiceByName.restype = ctypes.c_int
        self._lib.espeak_TextToPhonemes.argtypes = [
            ctypes.POINTER(ctypes.c_char_p),
            ctypes.c_int,
            ctypes.c_int,
        ]
        self._lib.espeak_TextToPhonemes.restype = ctypes.c_char_p
        if self._lib.espeak_Initialize(_AUDIO_OUTPUT_SYNCHRONOUS, 0, data_path.encode(), 0) < 0:
            raise EspeakUnavailable(f"espeak-ng could not start with data in {data_path}")
        if self._lib.espeak_SetVoiceByName(voice.encode()) != 0:
            raise EspeakUnavailable(f"espeak-ng has no voice {voice!r}")
        self._mode = _IPA | _TIE | (ord(_TIE_CHARACTER) << 8)

    def phonemes(self, text: str) -> str:
        """The phonemes of `text` (a word or a short phrase), the ties written as "^"."""
        pointer = ctypes.c_char_p(text.encode("utf-8"))
        clauses: list[str] = []
        for _ in range(_MAX_CLAUSES):
            if not pointer.value:
                break
            chunk = self._lib.espeak_TextToPhonemes(ctypes.byref(pointer), _CHARS_UTF8, self._mode)
            if chunk:
                clauses.append(chunk.decode("utf-8"))
        return " ".join(clauses).replace(_TIE_CHARACTER, "^").strip()
