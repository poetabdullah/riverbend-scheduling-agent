"""Text to the speech engine's phonemes, so no word is skipped or spelled out (A-42, R-186).

The engine would look each word up in its lexicon and silently skip the ones it lacks: names,
many plurals, "that's". Instead the whole utterance is phonemized here and handed over as
phonemes. A word is taken from the lexicon (so a sentence of known words sounds exactly as
before), else from a short list of pronunciation overrides, else from espeak-ng, whose phonemes
are converted to the engine's set. Letters are spelled only as a last resort, when espeak-ng
returns nothing. Pure logic over three lookups; the library itself is wrapped in `espeak.py`.

The conversion table follows misaki (MIT, hexgrad), the phonemizer the Kokoro model was made with.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final

from riverbend.voice.rendering import digits

MAX_CHUNK_TOKENS: Final = 400  # the model takes at most 510 phoneme symbols at once
MAX_CACHED_WORDS: Final = 5000  # a call's names; the cache is emptied rather than grown without end
_LANGUAGE_MARK: Final = re.compile(
    r"\([a-z]{2,}(?:-[a-z0-9]+)?\)"
)  # espeak-ng writes "(zh)" on a switch
SENTENCE_END: Final = ".!?"
PUNCTUATION: Final = ",.!?;:"
_APOSTROPHES: Final = "'" + chr(0x2019)
_ITEM: Final = re.compile(
    rf"[^\W\d_]+(?:[{_APOSTROPHES}][^\W\d_]+)*|\d+|[{re.escape(PUNCTUATION)}]"
)
_ASCII_WORD: Final = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")

# The clinic's names that espeak-ng says wrongly, in the engine's phonemes.
PRONUNCIATIONS: Final = {
    "aetna": "ˈɛtnə",
}

_ESPEAK_TO_ENGINE: Final = sorted(
    {
        "ʔˌn̩": "ʔn", "ʔn̩": "ʔn",
        "a^ɪ": "I", "a^ʊ": "W", "d^ʒ": "ʤ", "e^ɪ": "A", "e": "A", "t^ʃ": "ʧ", "ɔ^ɪ": "Y",
        "ə^l": "ᵊl", "ʲo": "jo", "ʲə": "jə", "ʲ": "", "ɚ": "əɹ", "r": "ɹ", "x": "k", "ç": "k",
        "ɐ": "ə", "ɬ": "l", "̃": "",
        "ᵻ": "ɪ", "ᵿ": "ʊ",  # espeak-ng's reduced vowels; the engine has no symbol for them
    }.items(),
    key=lambda pair: -len(pair[0]),
)  # fmt: skip


def espeak_to_engine(ipa: str) -> str:
    """espeak-ng's IPA (ties written as "^") in the engine's phoneme symbols."""
    phonemes = ipa
    for old, new in _ESPEAK_TO_ENGINE:
        phonemes = phonemes.replace(old, new)
    phonemes = re.sub(r"(\S)̩", r"ᵊ\1", phonemes).replace("̩", "")
    phonemes = phonemes.replace("o^ʊ", "O").replace("ɜːɹ", "ɜɹ").replace("ɜː", "ɜɹ")
    phonemes = phonemes.replace("ɪə", "iə").replace("ː", "").replace("o", "ɔ")
    return phonemes.replace("ɾ", "T").replace("ʔ", "t").replace("^", "")


def load_lexicon(path: Path) -> dict[str, str]:
    """A sherpa-onnx Kokoro lexicon file as word to phonemes (the first entry of a word wins)."""
    words: dict[str, str] = {}
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            word, _, phonemes = line.rstrip("\n").partition(" ")
            words.setdefault(word.lower(), phonemes.replace(" ", ""))
    return words


def load_tokens(path: Path) -> frozenset[str]:
    """The symbols the engine accepts: the first column of its tokens file (a space is one)."""
    symbols: set[str] = set()
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            line = line.rstrip("\n")
            if line:
                symbols.add(line.rsplit(" ", 1)[0])
    return frozenset(symbols)


def _cut(chunk: str) -> list[str]:
    """`chunk` in pieces of at most MAX_CHUNK_TOKENS symbols, cut at a space when there is one."""
    pieces: list[str] = []
    while len(chunk) > MAX_CHUNK_TOKENS:
        cut = chunk.rfind(" ", 0, MAX_CHUNK_TOKENS)
        if cut <= 0:
            cut = MAX_CHUNK_TOKENS
        pieces.append(chunk[:cut].rstrip())
        chunk = chunk[cut:].lstrip()
    return [*pieces, chunk] if chunk else pieces


class Phonemizer:
    def __init__(
        self,
        lexicon: Mapping[str, str],
        tokens: frozenset[str],
        say: Callable[[str], str],
    ) -> None:
        self._lexicon = lexicon
        self._tokens = tokens
        self._say = say
        self._cache: dict[str, str] = {}
        self.dropped: Counter[str] = Counter()  # symbols espeak-ng wrote that the engine lacks
        self.skipped: Counter[str] = Counter()  # words with no sound at all (nothing to say)

    def words(self, text: str) -> list[tuple[str, str]]:
        """Each word or punctuation mark of `text` with its phonemes.

        A word with no sound at all (a character espeak-ng and the letters both give nothing for)
        has empty phonemes and is counted in `skipped`; every other word has some."""
        items: list[tuple[str, str]] = []
        for match in _ITEM.finditer(text):
            item = match[0]
            if item in PUNCTUATION:
                items.append((item, item))
            elif item.isdigit():
                items.extend((digit, self._word(digit)) for digit in digits(item).split())
            else:
                items.append((item, self._word(item)))
        for written, phonemes in items:
            if not phonemes:
                self.skipped[written] += 1
        return items

    def chunks(self, text: str) -> list[str]:
        """The phonemes of `text` in pieces the engine accepts, cut at sentence ends.

        A piece is never only punctuation: it is attached to the piece before it."""
        chunks: list[str] = []
        current = ""
        for written, phonemes in self.words(text):
            if not phonemes:
                continue
            if written in PUNCTUATION:
                if not current:
                    if chunks:  # a mark with nothing before it joins the piece before
                        chunks[-1] += phonemes
                    continue
                current += phonemes
                if written in SENTENCE_END or len(current) > MAX_CHUNK_TOKENS:
                    chunks.append(current)
                    current = ""
                continue
            if current and len(current) + len(phonemes) > MAX_CHUNK_TOKENS:
                chunks.append(current)
                current = ""
            current += (" " if current else "") + phonemes
        if current:
            chunks.append(current)
        return [piece for chunk in chunks for piece in _cut(chunk)]

    def _word(self, word: str) -> str:
        text = word.replace(chr(0x2019), "'")
        key = text.lower()
        # An acronym in capitals ("ID", "US", "MRI") is read by espeak-ng as an acronym; the
        # lexicon holds the words "id" and "us" and would say those.
        acronym = len(text) > 1 and text.isascii() and text.isupper()
        if _ASCII_WORD.fullmatch(key):
            if key in PRONUNCIATIONS:
                return PRONUNCIATIONS[key]
            if key in self._lexicon and not acronym:
                return self._lexicon[key]
        if text not in self._cache:
            if len(self._cache) >= MAX_CACHED_WORDS:
                self._cache.clear()
            self._cache[text] = self._from_espeak(text) or self._spelled(key)
        return self._cache[text]

    def _from_espeak(self, word: str) -> str:
        converted = espeak_to_engine(_LANGUAGE_MARK.sub("", self._say(word)))
        kept = "".join(char for char in converted if char in self._tokens)
        self.dropped.update(char for char in converted if char not in self._tokens and char != " ")
        return " ".join(kept.split())

    def _spelled(self, word: str) -> str:
        """The letters one by one: the last resort for a word espeak-ng cannot say."""
        letters = [self._lexicon[char] for char in word.lower() if char in self._lexicon]
        return " ".join(letters)
