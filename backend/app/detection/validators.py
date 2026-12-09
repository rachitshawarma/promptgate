"""Checksums and rule validators for Indian identifiers and secrets."""

from __future__ import annotations

import math
from collections import Counter

# ---- Verhoeff (Aadhaar) ----------------------------------------------------
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(number: str) -> bool:
    """True if the digit string passes the Verhoeff checksum."""
    if not number or not number.isascii() or not number.isdigit():
        return False
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def aadhaar_valid(digits: str) -> bool:
    return len(digits) == 12 and digits[0] in "23456789" and verhoeff_valid(digits)


# ---- PAN -----------------------------------------------------------------
PAN_HOLDER_TYPES = set("PCHFATBLJG")


def pan_valid(pan: str) -> bool:
    """Format already matched; check the 4th letter (holder type)."""
    return len(pan) == 10 and pan[3].upper() in PAN_HOLDER_TYPES


# ---- GSTIN ---------------------------------------------------------------
_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14.upper()):
        product = _GST_CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _GST_CHARS[(36 - total % 36) % 36]


def gstin_valid(gstin: str) -> bool:
    g = gstin.upper()
    if len(g) != 15 or any(c not in _GST_CHARS for c in g):
        return False
    if not (g[:2].isdigit() and 1 <= int(g[:2]) <= 38):
        return False
    return pan_valid(g[2:12]) and g[13] == "Z" and gstin_check_char(g[:14]) == g[14]


# ---- Vehicle registration -------------------------------------------------
VEHICLE_STATE_CODES = frozenset(
    "AN AP AR AS BR CG CH DD DL DN GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ "
    "NL OD OR PB PY RJ SK TN TR TS UA UK UP WB".split()
)


def vehicle_state_valid(code: str) -> bool:
    return code.upper() in VEHICLE_STATE_CODES


# ---- IPv4 ----------------------------------------------------------------
def ipv4_valid(ip: str) -> bool:
    parts = ip.split(".")
    return len(parts) == 4 and all(p.isdigit() and len(p) <= 3 and int(p) <= 255 for p in parts)


# ---- Entropy -------------------------------------------------------------
def shannon_entropy(s: str) -> float:
    """Shannon entropy in bits per character."""
    if not s:
        return 0.0
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in Counter(s).values())
