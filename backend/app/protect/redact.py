"""Typed, numbered placeholders ([PERSON_1]) and restoring them in the LLM reply."""

from __future__ import annotations

import re


class Redactor:
    """Per-request placeholder table: the same value always gets the same placeholder."""

    def __init__(self) -> None:
        self._by_value: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}
        self.mapping: dict[str, str] = {}  # placeholder -> first original text

    def placeholder(self, entity_type: str, value: str) -> str:
        key = (entity_type, value.strip().casefold())
        found = self._by_value.get(key)
        if found:
            return found
        n = self._counts.get(entity_type, 0) + 1
        self._counts[entity_type] = n
        ph = f"[{entity_type}_{n}]"
        self._by_value[key] = ph
        self.mapping[ph] = value
        return ph


_PH = re.compile(r"\[\s*([A-Za-z_]+_\d+)\s*\]")


def restore(text: str, mapping: dict[str, str]) -> str:
    """Swap placeholders back to the originals (single pass; tolerant of case/inner spaces)."""
    if not mapping:
        return text
    by_name = {ph[1:-1].upper(): original for ph, original in mapping.items()}

    def sub(m: re.Match[str]) -> str:
        return by_name.get(m.group(1).upper(), m.group(0))

    return _PH.sub(sub, text)
