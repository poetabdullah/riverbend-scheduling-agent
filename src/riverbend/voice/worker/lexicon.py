"""Never let the speech engine drop a word (A-41, R-186).

The engine looks every word up in a pronunciation lexicon and silently skips the ones it does not
find: "Riverbend", "Aetna", "that's", a patient called "Xiomara". This guard runs on the text just
before synthesis and rewrites each unknown word into words the lexicon has: a respelling for the
clinic's own names, "that is" for a missing contraction, two known words for a compound, and as a
last resort the letters one by one. Pure logic over a lookup function; the lexicon file is read in
`engines.py`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Final

from riverbend.voice.rendering import digits

Known = Callable[[str], bool]

# Words the lexicon lacks that the clinic says often. Each respelling is made of lexicon words
# (a real-model test checks it), approximating the sound.
RESPELLINGS: Final = {
    "riverbend": "river bend",
    "aetna": "at na",
    "cigna": "sig na",
    "humana": "hue mana",
}
_IS_CONTRACTIONS: Final = frozenset(
    {"that", "what", "who", "where", "how", "when", "why", "here", "there", "it"}
)
CURLY: Final = chr(0x2019)  # the apostrophe a recogniser or a model may write
_WORD: Final = re.compile(rf"[A-Za-z]+(?:['{CURLY}][A-Za-z]+)*|\d+")
_MIN_PART: Final = 4  # a compound is cut only into two real words, never "ras hid"
_MIN_BASE: Final = 3


def load_lexicon(path: Path) -> frozenset[str]:
    """The words of a sherpa-onnx Kokoro lexicon file (one word and its phonemes per line)."""
    words: set[str] = set()
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            word, _, _ = line.partition(" ")
            words.add(word.lower())
    return frozenset(words)


def _spell_letters(word: str) -> str:
    return " ".join(char.upper() for char in word if char.isalpha())


def _bases(word: str) -> list[str]:
    """Words this one may be an inflection of: "openings" gives "opening", "verified" "verify"."""
    found: list[str] = []
    if word.endswith("ies"):
        found.append(word[:-3] + "y")
    if word.endswith("ied"):
        found.append(word[:-3] + "y")
    if word.endswith("ing"):
        stem = word[:-3]
        found += [stem, stem + "e"] + ([stem[:-1]] if stem[-2:-1] == stem[-1:] else [])
    for ending in ("ed", "es", "d", "s", "ly"):
        if word.endswith(ending) and not word.endswith("ss"):
            stem = word[: -len(ending)]
            found += [stem] + ([stem[:-1]] if stem[-2:-1] == stem[-1:] else [])
    return [base for base in found if len(base) >= _MIN_BASE]


_CONTRACTED: Final = {"ll": "will", "re": "are", "ve": "have", "d": "would", "m": "am"}
_NOT_STEMS: Final = {"ca": "can", "wo": "will", "sha": "shall"}  # can't, won't, shan't


def _contraction(lower: str, known: Known) -> str | None:
    """A contraction the lexicon lacks, said in full ("can't" as "can not"), or None."""
    if lower.endswith("n't"):
        stem = lower[:-3]
        return f"{_NOT_STEMS.get(stem, _word(stem, known))} not"
    stem, _, ending = lower.rpartition("'")
    if ending in _CONTRACTED and stem:
        return f"{_word(stem, known)} {_CONTRACTED[ending]}"
    if ending == "s" and stem in _IS_CONTRACTIONS:
        return f"{stem} is"
    if ending == "s" and known(stem):
        return stem  # a possessive: the name is said, the "s" sound is lost
    return None


def _unknown_word(lower: str, known: Known) -> str:
    """A replacement for one word the lexicon does not have (lower case, apostrophes as '")."""
    if lower in RESPELLINGS:
        return RESPELLINGS[lower]
    if "'" in lower:
        spoken = _contraction(lower, known)
        if spoken is not None:
            return spoken
        return " ".join(_word(part, known) for part in lower.split("'") if part)
    for base in _bases(lower):
        if known(base):
            return base  # the plural or tense is lost, the word is said
    for cut in range(len(lower) - _MIN_PART, _MIN_PART - 1, -1):
        left, right = lower[:cut], lower[cut:]
        if known(left) and known(right):
            return f"{left} {right}"
    return _spell_letters(lower)


def _word(token: str, known: Known) -> str:
    if token.isdigit():
        return digits(token)
    lower = token.lower().replace(CURLY, "'")
    # A word the lexicon has is kept as written, with a straight apostrophe (it keys on that).
    return token.replace(CURLY, "'") if known(lower) else _unknown_word(lower, known)


_NOT_SAYABLE = re.compile(rf"[^A-Za-z0-9 '{CURLY},.?!;:-]")
_STRAY_APOSTROPHE = re.compile(rf"(?<![A-Za-z])['{CURLY}]|['{CURLY}](?![A-Za-z])")
_LETTER_DIGIT_EDGE = re.compile(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])")


_LETTER_FORMS: Final = str.maketrans(
    {"\u00df": "ss", "\u00f8": "o", "\u00d8": "O", "\u0111": "d", "\u0110": "D", "\u0142": "l",
     "\u0141": "L", "\u00e6": "ae", "\u00c6": "AE", "\u0153": "oe", "\u0152": "OE"}
)  # fmt: skip


def plain_letters(text: str) -> str:
    """Accents removed so a name keeps its letters: "Jos\u00e9" is "Jose", never "Jos"."""
    decomposed = unicodedata.normalize("NFKD", text.translate(_LETTER_FORMS))
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def tidy(text: str) -> str:
    """Punctuation the engine would glue to a word ("(Health", "hours'", "A9E3") set apart."""
    text = _NOT_SAYABLE.sub(
        " ", plain_letters(text)
    )  # brackets, slashes, symbols: "America/Denver" is two words
    text = _STRAY_APOSTROPHE.sub(" ", text)
    return " ".join(_LETTER_DIGIT_EDGE.sub(" ", text).split())


def guard_unknown_words(text: str, known: Known) -> str:
    """`text` with every word the lexicon lacks rewritten into words it has."""
    return _WORD.sub(lambda match: _word(match[0], known), tidy(text))
