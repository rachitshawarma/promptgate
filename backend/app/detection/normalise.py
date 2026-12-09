"""Unicode cleanup + joining of spaced/hyphenated digit groups, with an offset map.

`Normalised.offsets[i]` is the index in the ORIGINAL text of `Normalised.text[i]`,
so any span found on the normalised text can be mapped back exactly.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_PUNCT = {
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
    "―": "-", "−": "-",
    "‘": "'", "’": "'", "“": '"', "”": '"',
}
_DIGIT_RUN = re.compile(r"(?<!\d)\d+(?:[ -]\d+)*")
_PHONE_PREFIXES = {"91", "0", "091"}


@dataclass(frozen=True)
class Normalised:
    original: str
    text: str
    offsets: list[int]

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Map a [start, end) range on `text` to a range on `original`."""
        if end <= start:
            pos = self.offsets[start] if start < len(self.offsets) else len(self.original)
            return pos, pos
        return self.offsets[start], self.offsets[end - 1] + 1


def _clean_chars(original: str) -> tuple[list[str], list[int]]:
    chars: list[str] = []
    offsets: list[int] = []
    for i, ch in enumerate(original):
        if ch in "\n\r\t":
            out = ch
        elif unicodedata.category(ch) == "Cf":  # zero-width, soft hyphen, bidi marks
            continue
        elif unicodedata.category(ch) == "Cc":
            out = " "
        elif ch.isdecimal() and not ch.isascii():  # Devanagari etc. digits
            out = str(unicodedata.decimal(ch))
        else:
            out = _PUNCT.get(ch) or unicodedata.normalize("NFKC", ch)
            out = _PUNCT.get(out, out)
        for c in out:
            chars.append(c)
            offsets.append(i)
    return chars, offsets


def _separators_to_drop(text: str) -> set[int]:
    """Indexes of the space/hyphen characters to remove so digit groups join."""
    drop: set[int] = set()
    for m in _DIGIT_RUN.finditer(text):
        run = m.group()
        groups = re.split(r"[ -]", run)
        if len(groups) < 2:
            continue
        # position of each separator inside the run
        seps = [m.start() + i for i, c in enumerate(run) if c in " -"]
        sizes = [len(g) for g in groups]
        if sizes == [4, 4, 4]:
            drop.update(seps)  # Aadhaar 4-4-4
        elif sizes[-2:] == [5, 5] and (len(sizes) == 2 or (len(sizes) == 3 and groups[0] in _PHONE_PREFIXES)):
            drop.add(seps[-1])  # phone 5-5 (optionally after a 91 / 0 prefix)
        elif sizes[-3:] == [3, 3, 4] and (len(sizes) == 3 or (len(sizes) == 4 and groups[0] in _PHONE_PREFIXES)):
            drop.update(seps[-2:])  # phone 3-3-4
    return drop


def normalise(original: str) -> Normalised:
    chars, offsets = _clean_chars(original)
    drop = _separators_to_drop("".join(chars))
    if drop:
        keep = [i for i in range(len(chars)) if i not in drop]
        chars = [chars[i] for i in keep]
        offsets = [offsets[i] for i in keep]
    return Normalised(original=original, text="".join(chars), offsets=offsets)
