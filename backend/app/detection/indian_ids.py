"""Rule detectors for Indian identifiers. Each takes normalised text and returns spans."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable

from app.detection.rules_common import rule_span
from app.detection.types import Span
from app.detection.validators import (
    VEHICLE_STATE_CODES,
    aadhaar_valid,
    gstin_valid,
    ipv4_valid,
    pan_valid,
    vehicle_state_valid,
)

# Configurable list of UPI payment-service-provider handles.
UPI_PSPS: tuple[str, ...] = (
    "okaxis", "oksbi", "okhdfcbank", "okicici", "ybl", "ibl", "axl", "paytm", "upi", "apl",
)

_NB = r"(?<![A-Za-z0-9])"   # not preceded by alphanumeric
_NA = r"(?![A-Za-z0-9])"    # not followed by alphanumeric

_AADHAAR = re.compile(rf"{_NB}[2-9]\d{{11}}{_NA}")
_PAN = re.compile(rf"{_NB}[A-Z]{{5}}[0-9]{{4}}[A-Z]{_NA}", re.I)
_GSTIN = re.compile(rf"{_NB}\d{{2}}[A-Z]{{5}}\d{{4}}[A-Z][A-Z0-9]Z[A-Z0-9]{_NA}", re.I)
_IFSC = re.compile(rf"{_NB}[A-Z]{{4}}0(?=[A-Z0-9]*\d)[A-Z0-9]{{6}}{_NA}", re.I)
_PHONE = re.compile(rf"{_NB}(?:(?:\+91|91|0)[ -]?)?[6-9]\d{{9}}(?![A-Za-z0-9@]|\.\w)")
_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![A-Za-z0-9-])"
)
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
_IPV6 = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
_VEHICLE = re.compile(rf"{_NB}([A-Z]{{2}})[ -]?\d{{1,2}}[ -]?(?:[A-Z][ -]?){{1,3}}\d{{4}}{_NA}", re.I)


def _upi_pattern(psps: tuple[str, ...]) -> re.Pattern[str]:
    alt = "|".join(sorted(map(re.escape, psps), key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9._@-])[A-Za-z0-9._-]{{2,64}}@(?:{alt})(?![A-Za-z0-9]|\.[A-Za-z0-9])", re.I)


_UPI = _upi_pattern(UPI_PSPS)


def detect_aadhaar(text: str) -> list[Span]:
    # First digit 2-9 is part of the format; the Verhoeff checksum is the validation.
    return [rule_span("AADHAAR", m.start(), m.end(), text, aadhaar_valid(m.group())) for m in _AADHAAR.finditer(text)]


def detect_pan(text: str) -> list[Span]:
    return [rule_span("PAN", m.start(), m.end(), text, pan_valid(m.group())) for m in _PAN.finditer(text)]


def detect_gstin(text: str) -> list[Span]:
    return [rule_span("GSTIN", m.start(), m.end(), text, gstin_valid(m.group())) for m in _GSTIN.finditer(text)]


def detect_upi(text: str, psps: tuple[str, ...] | None = None) -> list[Span]:
    pattern = _UPI if psps is None else _upi_pattern(psps)
    return [rule_span("UPI_ID", m.start(), m.end(), text, True) for m in pattern.finditer(text)]


def detect_ifsc(text: str) -> list[Span]:
    return [rule_span("IFSC", m.start(), m.end(), text, True) for m in _IFSC.finditer(text)]


def detect_phone(text: str) -> list[Span]:
    return [rule_span("PHONE_IN", m.start(), m.end(), text, True) for m in _PHONE.finditer(text)]


def detect_vehicle(text: str) -> list[Span]:
    spans = []
    for m in _VEHICLE.finditer(text):
        code = m.group(1)
        if vehicle_state_valid(code):
            spans.append(rule_span("VEHICLE_IN", m.start(), m.end(), text, True))
        elif m.group().isupper():  # unknown state code: keep only if typed in capitals
            spans.append(rule_span("VEHICLE_IN", m.start(), m.end(), text, False))
    return spans


def detect_email(text: str) -> list[Span]:
    return [rule_span("EMAIL", m.start(), m.end(), text, True) for m in _EMAIL.finditer(text)]


def detect_ip(text: str) -> list[Span]:
    spans = [rule_span("IP_ADDRESS", m.start(), m.end(), text, ipv4_valid(m.group())) for m in _IPV4.finditer(text)]
    for m in _IPV6.finditer(text):
        if not re.search(r"[0-9A-Fa-f]", m.group()):
            continue
        try:
            ipaddress.IPv6Address(m.group())
        except ValueError:
            continue
        spans.append(rule_span("IP_ADDRESS", m.start(), m.end(), text, True))
    return spans


DETECTORS: list[Callable[[str], list[Span]]] = [
    detect_aadhaar, detect_pan, detect_gstin, detect_upi, detect_ifsc,
    detect_phone, detect_vehicle, detect_email, detect_ip,
]
__all__ = ["DETECTORS", "UPI_PSPS", "VEHICLE_STATE_CODES"]
