"""Tests for the detection engine. All identifiers are generated fake values."""

from __future__ import annotations

import random

import pytest

from app.detection import detect
from app.detection.cli import format_table
from app.detection.gazetteer import detect_names, load_names, load_places
from app.detection.merge import merge_spans
from app.detection.ner import NERBackend, SpacyNER
from app.detection.normalise import normalise
from app.detection.types import Span
from app.detection.validators import (
    aadhaar_valid, gstin_check_char, gstin_valid, ipv4_valid, pan_valid,
    shannon_entropy, vehicle_state_valid, verhoeff_valid,
)

# ---- independent test helpers (own Verhoeff/GSTIN implementations) -------------
_D = [[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],
      [4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],
      [8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]]
_P = [[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],
      [9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_check_digit(payload: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(payload)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return str(_INV[c])


def make_aadhaar(seed: int = 1) -> str:
    rng = random.Random(seed)
    payload = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(10))
    return payload + verhoeff_check_digit(payload)


def make_bad_aadhaar(seed: int = 1) -> str:
    good = make_aadhaar(seed)
    return good[:-1] + str((int(good[-1]) + 1) % 10)


def make_gstin(state: str = "27", pan: str = "ABCPE1234F", entity: str = "1") -> str:
    base = f"{state}{pan}{entity}Z"
    return base + gstin_check_char(base)


def grouped(n: str, sep: str = " ") -> str:
    return sep.join([n[:4], n[4:8], n[8:]])


def spans_of(text: str, kind: str | None = None, **kw):
    spans = detect(text, use_ner=False, **kw).spans
    return [s for s in spans if kind is None or s.type == kind]


def one(text: str, kind: str):
    found = spans_of(text, kind)
    assert len(found) == 1, f"expected one {kind} in {text!r}, got {found}"
    return found[0]


# ---- validators -----------------------------------------------------------------
def test_verhoeff_known_vector():
    assert verhoeff_valid("2363") and not verhoeff_valid("2364")


def test_generated_aadhaar_is_valid_and_bad_is_not():
    assert aadhaar_valid(make_aadhaar(5)) and not aadhaar_valid(make_bad_aadhaar(5))


def test_aadhaar_cannot_start_with_0_or_1():
    assert not aadhaar_valid("0" + make_aadhaar(2)[1:])


def test_gstin_algorithm_matches_independent_generator():
    g = make_gstin()
    assert gstin_valid(g) and not gstin_valid(g[:-1] + ("A" if g[-1] != "A" else "B"))


def test_gstin_state_code_range():
    assert not gstin_valid(make_gstin(state="45"))
    assert not gstin_valid(make_gstin(state="00"))


def test_pan_holder_type():
    assert pan_valid("ABCPE1234F") and pan_valid("ABCCE1234F") and not pan_valid("ABCXE1234F")


def test_vehicle_state_codes():
    assert vehicle_state_valid("MH") and vehicle_state_valid("dl") and not vehicle_state_valid("ZZ")


def test_ipv4_octets():
    assert ipv4_valid("192.168.1.1") and not ipv4_valid("256.1.1.1") and not ipv4_valid("1.2.3")


def test_entropy():
    assert shannon_entropy("aaaa") == 0 and shannon_entropy("abcd") == pytest.approx(2.0)
    assert shannon_entropy("") == 0


# ---- Aadhaar ----------------------------------------------------------------
@pytest.mark.parametrize("sep", ["", " ", "-"])
def test_valid_aadhaar_formats(sep):
    n = make_aadhaar(3)
    s = one(f"my aadhaar is {grouped(n, sep)} ok", "AADHAAR")
    assert s.validated and s.confidence >= 0.97 and s.severity == "CRITICAL" and s.source == "rule"


def test_invalid_aadhaar_kept_at_low_confidence():
    n = make_bad_aadhaar(4)
    s = one(f"ref {n} done", "AADHAAR")
    assert not s.validated and s.confidence == pytest.approx(0.55)


def test_invalid_aadhaar_with_context_gets_boost():
    s = one(f"aadhaar {make_bad_aadhaar(4)}", "AADHAAR")
    assert s.confidence == pytest.approx(0.65)


def test_order_id_starting_with_1_is_not_aadhaar():
    assert not spans_of("Order 123456789012 shipped", "AADHAAR")


def test_aadhaar_not_matched_inside_longer_number():
    assert not spans_of("card 1234567890123456", "AADHAAR")


def test_sixteen_digit_card_with_spaces_not_joined():
    assert not spans_of("card 4111 1111 1111 1111", "AADHAAR")


def test_dummy_aadhaar_penalised():
    s = one(f"dummy aadhaar {make_aadhaar(9)} for testing", "AADHAAR")
    assert s.confidence < 0.80


# ---- offsets / normalisation ----------------------------------------------------
def test_offsets_map_back_with_spaces():
    n = make_aadhaar(6)
    text = f"id: {grouped(n)} end"
    s = one(text, "AADHAAR")
    assert text[s.start:s.end] == grouped(n) == s.text


def test_offsets_map_back_with_hyphens_and_prefix():
    text = "call +91 98765-43210 now"
    s = one(text, "PHONE_IN")
    assert text[s.start:s.end] == s.text == "+91 98765-43210"


def test_normalise_joins_and_maps():
    text = "a 2345 6789 0123 b"
    nm = normalise(text)
    assert nm.text == "a 234567890123 b"
    assert nm.to_original(2, 14) == (2, 16)
    assert len(nm.offsets) == len(nm.text)


def test_normalise_strips_zero_width_and_fullwidth_digits():
    text = "pan​ ＡＢＣＰＥ１２３４Ｆ"
    nm = normalise(text)
    assert "​" not in nm.text and "ABCPE1234F" in nm.text
    start = nm.text.index("ABCPE")
    s, e = nm.to_original(start, start + 10)
    assert text[s:e] == "ＡＢＣＰＥ１２３４Ｆ"


def test_normalise_devanagari_digits():
    assert normalise("९८७६५४३२१०").text == "9876543210"


def test_normalise_dash_variants():
    assert normalise("98765–43210").text == "9876543210"


def test_spans_in_text_with_zero_width_use_original_offsets():
    n = make_aadhaar(8)
    text = f"​​UID {n[:4]}​ {n[4:8]} {n[8:]}"
    s = one(text, "AADHAAR")
    assert text[s.start:s.end] == s.text and s.text.replace("​", "").replace(" ", "") == n


# ---- PAN ------------------------------------------------------------------
def test_valid_pan():
    s = one("PAN ABCPE1234F here", "PAN")
    assert s.validated and s.confidence >= 0.97 and s.severity == "HIGH"


def test_pan_invalid_holder_type_kept_low():
    s = one("ref ABCXE1234F ok", "PAN")
    assert not s.validated and s.confidence == pytest.approx(0.55)


def test_pan_lowercase_matches():
    assert one("pan abcpe1234f", "PAN").validated


def test_pan_not_inside_longer_token():
    assert not spans_of("XABCPE1234FX", "PAN")


def test_cooking_pan_is_not_pan():
    assert not spans_of("heat the pan on the stove, then add oil", "PAN")
    assert not spans_of("pan masala", "PAN")


def test_pan_inside_gstin_not_double_counted():
    g = make_gstin()
    assert not spans_of(f"gst {g}", "PAN") and one(f"gst {g}", "GSTIN").validated


# ---- GSTIN -------------------------------------------------------------------
def test_valid_gstin():
    s = one(f"GSTIN: {make_gstin('07', 'AAACP1234C', '2')}", "GSTIN")
    assert s.validated and s.confidence >= 0.97


def test_gstin_bad_checksum_kept_low():
    g = make_gstin()
    bad = g[:-1] + ("A" if g[-1] != "A" else "B")
    s = one(f"gstin {bad}", "GSTIN")
    assert not s.validated and s.confidence < 0.75


# ---- UPI ---------------------------------------------------------------------
@pytest.mark.parametrize("psp", ["okaxis", "oksbi", "okhdfcbank", "okicici", "ybl", "ibl", "axl", "paytm", "upi", "apl"])
def test_upi_handles(psp):
    s = one(f"pay rohit.v@{psp} now", "UPI_ID")
    assert s.text == f"rohit.v@{psp}" and s.validated


def test_upi_with_trailing_period():
    assert one("send to asha99@ybl.", "UPI_ID").text == "asha99@ybl"


def test_phone_number_upi():
    assert one("9876543210@paytm", "UPI_ID").text == "9876543210@paytm"
    assert not spans_of("9876543210@paytm", "PHONE_IN")


def test_email_is_not_upi():
    assert not spans_of("mail me at john@gmail.com", "UPI_ID")
    assert one("mail me at john@gmail.com", "EMAIL").text == "john@gmail.com"


# ---- IFSC ------------------------------------------------------------------
def test_ifsc():
    assert one("IFSC HDFC0001234 branch", "IFSC").text == "HDFC0001234"


def test_not_ifsc():
    assert not spans_of("ABCD1234567", "IFSC")


# ---- phone ------------------------------------------------------------------
@pytest.mark.parametrize("raw", ["9876543210", "+91 9876543210", "+91-98765-43210", "98765 43210",
                                 "09876543210", "919876543210", "987-654-3210"])
def test_phone_formats(raw):
    s = one(f"call me on {raw} please", "PHONE_IN")
    assert s.validated
    assert s.text.replace(" ", "").replace("-", "").endswith("9876543210")


def test_phone_must_start_6_to_9():
    assert not spans_of("number 5876543210", "PHONE_IN")


def test_ten_digit_inside_longer_number_not_phone():
    assert not spans_of("id 98765432101234", "PHONE_IN")


def test_phone_with_hinglish_context():
    assert one("mera number 9876543210 hai", "PHONE_IN").confidence >= 0.97


# ---- vehicle ---------------------------------------------------------------
@pytest.mark.parametrize("plate", ["MH12AB1234", "MH 12 AB 1234", "DL-8C-AF-5030", "KA01A1234", "tn09xy9999"])
def test_vehicle_plates(plate):
    s = one(f"gaadi number {plate} hai", "VEHICLE_IN")
    assert s.validated


def test_vehicle_unknown_state_low_confidence():
    s = one("plate ZZ12AB1234", "VEHICLE_IN")
    assert not s.validated and s.confidence < 0.75


# ---- email & IP -----------------------------------------------------------
def test_emails():
    assert one("write to first.last+tag@sub.example.co.in.", "EMAIL").text == "first.last+tag@sub.example.co.in"


def test_not_email_without_domain_dot():
    assert not spans_of("rohit@localhost", "EMAIL")


def test_ipv4():
    s = one("server at 192.168.1.10 is down", "IP_ADDRESS")
    assert s.validated and s.text == "192.168.1.10"


def test_ipv4_bad_octet_kept_low():
    s = one("server 999.168.1.10", "IP_ADDRESS")
    assert not s.validated and s.confidence < 0.75


def test_ipv6():
    assert one("host 2001:0db8:85a3:0000:0000:8a2e:0370:7334 up", "IP_ADDRESS").validated
    assert one("loopback ::1 ok", "IP_ADDRESS").text == "::1"


def test_time_and_mac_are_not_ipv6():
    assert not spans_of("meeting at 10:30:45 today", "IP_ADDRESS")
    assert not spans_of("mac 00:1A:2B:3C:4D:5E", "IP_ADDRESS")


def test_version_number_not_ip():
    assert not spans_of("python 3.11.4", "IP_ADDRESS")


# ---- API keys ---------------------------------------------------------------
KEYS = {
    "openai": "sk-proj-9f8Ah2LmQ7xTz4Kd1Rp0Wb3Ys6Nc",
    "anthropic": "sk-ant-api03-Zq8Lm2Xv7Bn4Tk9Rw1Yc5Hd3",
    "aws": "AKIAQ7XK2MZP4HD9WB3N",
    "google": "AIzaSyD4k9Zq8Lm2Xv7Bn4Tk9Rw1Yc5Hd3Ef6Gh",
    "ghp": "ghp_Zq8Lm2Xv7Bn4Tk9Rw1Yc5Hd3Ef6Gh0Jk4Mn",
    "gho": "gho_Zq8Lm2Xv7Bn4Tk9Rw1Yc5Hd3Ef6Gh0Jk4Mn",
    "slack_b": "xoxb-2748391056-Zq8Lm2Xv7Bn4Tk9Rw1Yc5",
    "slack_p": "xoxp-2748391056-Zq8Lm2Xv7Bn4Tk9Rw1Yc5",
}


@pytest.mark.parametrize("name", sorted(KEYS))
def test_known_prefix_keys(name):
    s = one(f"use {KEYS[name]} for the call", "API_KEY")
    assert s.text == KEYS[name] and s.validated and s.severity == "CRITICAL"


def test_bearer_token_span_is_token_only():
    tok = "eyJhbGciOiJIUzI1NiJ9.Zq8Lm2Xv7Bn4Tk9Rw1Yc5"
    text = f"Authorization: Bearer {tok}"
    s = one(text, "API_KEY")
    assert s.text == tok


def test_generic_key_value_high_entropy():
    s = one("STRIPE_SECRET=Zq8Lm2Xv7Bn4Tk9Rw1Yc5Hd3", "API_KEY")
    assert s.text == "Zq8Lm2Xv7Bn4Tk9Rw1Yc5Hd3"


def test_generic_key_value_low_entropy_ignored():
    assert not spans_of("api_key=aaaaaaaaaaaa", "API_KEY")
    assert not spans_of("max_token=12345678", "API_KEY")


def test_dummy_key_is_low_confidence():
    found = spans_of("dummy keys like sk-xxxxxxxxxxxx are fine", "API_KEY")
    assert all(s.confidence < 0.5 for s in found)


def test_aws_example_key_low_confidence():
    found = spans_of("AKIAIOSFODNN7EXAMPLE", "API_KEY")
    assert found and found[0].confidence < 0.75


# ---- passwords --------------------------------------------------------------
@pytest.mark.parametrize("text,value", [
    ("password: Summer@2026", "Summer@2026"),
    ("password=Summer@2026", "Summer@2026"),
    ("PASSWD = hunter2!x", "hunter2!x"),
    ("pwd: Qx7#mLp", "Qx7#mLp"),
    ("my password is Summer@2026.", "Summer@2026"),
    ("DB password is Summer@2026", "Summer@2026"),
    ("mera password Summer@2026 hai", "Summer@2026"),
    ("mera password admin123 hai", "admin123"),
    ("password hai Summer@2026", "Summer@2026"),
    ("pwd Summer@2026", "Summer@2026"),
])
def test_passwords(text, value):
    s = one(text, "PASSWORD")
    assert s.text == value and s.validated and s.severity == "HIGH"


@pytest.mark.parametrize("text", [
    "I forgot my password",
    "password reset hai",
    "your password is required",
    "password = input('enter: ')",
    "password: ",
    "the pass is closed",
])
def test_password_negatives(text):
    assert not spans_of(text, "PASSWORD")


def test_password_with_double_confirm():
    text = "login: admin password: Qx7#mLp9"
    assert one(text, "PASSWORD").text == "Qx7#mLp9"


# ---- merge --------------------------------------------------------------------
def _sp(t, a, b, c, src="rule", valid=False, sev="MEDIUM"):
    return Span(t, a, b, "x" * (b - a), c, sev, src, valid)


def test_merge_validated_rule_beats_ner():
    out = merge_spans([_sp("PERSON", 0, 10, 0.99, "ner"), _sp("PAN", 2, 8, 0.97, valid=True)])
    assert [s.type for s in out] == ["PAN"]


def test_merge_higher_confidence_wins_otherwise():
    out = merge_spans([_sp("ORG", 0, 5, 0.7, "ner"), _sp("PERSON", 3, 8, 0.8, "ner")])
    assert [s.type for s in out] == ["PERSON"]


def test_merge_no_duplicates():
    out = merge_spans([_sp("EMAIL", 0, 5, 0.9, valid=True)] * 3)
    assert len(out) == 1


def test_merge_unvalidated_rule_vs_ner_by_confidence():
    out = merge_spans([_sp("AADHAAR", 0, 12, 0.55), _sp("PERSON", 0, 12, 0.8, "ner")])
    assert [s.type for s in out] == ["PERSON"]


def test_merge_output_has_no_overlaps_and_is_sorted():
    rng = random.Random(0)
    spans = []
    for _ in range(40):
        a = rng.randint(0, 80)
        spans.append(_sp(rng.choice(["PERSON", "ORG", "EMAIL"]), a, a + rng.randint(1, 15), rng.random(), rng.choice(["rule", "ner"])))
    out = merge_spans(spans)
    assert all(a.end <= b.start for a, b in zip(out, out[1:]))


# ---- gazetteer / NER ----------------------------------------------------------
def test_gazetteer_sizes_and_no_hinglish_stopword_collisions():
    first, sur = load_names()
    assert len(first) >= 400 and len(sur) >= 250
    stop = {"kal", "aaj", "bhai", "hai", "ko", "se", "ne", "ka", "ki", "ke", "mera", "meri", "aur", "pe",
            "baat", "kya", "nahi", "ab", "bhi", "to", "toh", "the", "and", "for", "ghar", "ji", "sir"}
    assert not (first | sur) & stop
    assert "pune" in load_places()


@pytest.mark.parametrize("text,expected", [
    ("kal rohit sharma se baat ki", "rohit sharma"),
    ("Rohit Verma ko bhejna", "Rohit Verma"),
    ("priya ko bol dena", "priya"),
    ("Please ask Priya today", "Priya"),
    ("RAJESH PATEL called", "RAJESH PATEL"),
    ("Mr Sharma will join", "Sharma"),
    ("Verma ji aaye the", "Verma"),
])
def test_gazetteer_names(text, expected):
    names = [s.text for s in detect_names(text)]
    assert expected in names, names


@pytest.mark.parametrize("text", [
    "kal main ghar ja raha hu",
    "kiran is a word here",   # lowercase lone first name, no cue
    "the sharma",             # lone surname, no cue
])
def test_gazetteer_negatives(text):
    assert not detect_names(text)


def test_gazetteer_confidence_is_060_when_alone():
    s = detect("kal rohit sharma se baat ki", ner=_NoModelNER()).spans[0]
    assert s.type == "PERSON" and s.source == "gazetteer" and s.confidence == pytest.approx(0.60)


class _NoModelNER(SpacyNER):
    """SpaCy backend whose model failed to load: only the gazetteer works."""

    def __init__(self) -> None:
        super().__init__(model_name="definitely_not_a_model")


def test_ner_missing_model_never_crashes():
    b = _NoModelNER()
    assert not b.available and b.error
    out = detect("Hi Priya from Pune, aadhaar " + make_aadhaar(2), ner=b)
    assert {s.type for s in out.spans} >= {"AADHAAR", "PERSON"}


def test_custom_backend_can_be_swapped_in():
    class Fake(NERBackend):
        name = "fake-muril"
        available = True  # type: ignore[assignment]

        def detect(self, text):
            i = text.find("Acme")
            return [Span("ORG", i, i + 4, "Acme", 0.9, "LOW", "ner")] if i >= 0 else []

    out = detect("I work at Acme Corp", ner=Fake())
    assert out.ner_backend == "fake-muril" and [s.text for s in out.spans] == ["Acme"]


def test_spacy_detects_person_org_location():
    out = detect("Satya Nadella of Microsoft visited Mumbai yesterday.")
    kinds = {s.type for s in out.spans}
    assert {"PERSON", "ORG", "LOCATION"} <= kinds
    assert out.ner_available


def test_indian_city_is_location_not_org():
    out = detect("Order shipped to Pune today")
    assert [s.type for s in out.spans if s.text == "Pune"] == ["LOCATION"]


# ---- Hinglish / mixed sentences (full pipeline, with NER) ------------------
def test_hinglish_mixed_sentence():
    n = make_aadhaar(11)
    text = f"bhai mera aadhaar {grouped(n)} hai aur PAN ABCPV1234K, Rohit Verma ko UPI rohit.v@okaxis pe 5000 bhejna"
    out = detect(text).spans
    by_type = {s.type: s for s in out}
    assert by_type["AADHAAR"].text == grouped(n) and by_type["AADHAAR"].validated
    assert by_type["PAN"].text == "ABCPV1234K"
    assert by_type["PERSON"].text == "Rohit Verma" and by_type["PERSON"].confidence >= 0.85
    assert by_type["UPI_ID"].text == "rohit.v@okaxis"
    assert all(text[s.start:s.end] == s.text for s in out)
    assert all(a.end <= b.start for a, b in zip(out, out[1:]))


def test_code_snippet_with_key_and_password():
    text = "Fix this code: OPENAI_KEY=sk-proj-9f8Ah2LmQ7xTz4Kd1Rp0Wb3Ys6Nc and DB password is Summer@2026"
    out = detect(text, use_ner=False).spans
    assert [(s.type, s.text) for s in out] == [
        ("API_KEY", "sk-proj-9f8Ah2LmQ7xTz4Kd1Rp0Wb3Ys6Nc"), ("PASSWORD", "Summer@2026")]


def test_order_id_sentence():
    text = "Order 123456789012 shipped to Pune, contact Priya at priya.k@example.com or 9876543210"
    out = detect(text).spans
    types = [(s.type, s.text) for s in out]
    assert ("EMAIL", "priya.k@example.com") in types and ("PHONE_IN", "9876543210") in types
    assert ("PERSON", "Priya") in types and ("LOCATION", "Pune") in types
    assert not any(s.type == "AADHAAR" for s in out)
    phone = next(s for s in out if s.type == "PHONE_IN")
    assert phone.confidence >= 0.97  # example.com inside the email must not penalise it


def test_invoice_and_order_numbers_are_clean():
    assert not detect("Invoice INV-2024-00123 for order #556677 total 4500", use_ner=False).spans


def test_empty_and_whitespace_input():
    assert detect("").spans == [] and detect("   \n ").spans == []


def test_unicode_hinglish_text_does_not_crash():
    out = detect("मेरा नंबर ९८७६५४३२१० है 😀", use_ner=False).spans
    assert [s.type for s in out] == ["PHONE_IN"]


def test_timing_reported():
    r = detect("hello", use_ner=False)
    assert {"normalise", "rules", "ner", "merge", "total"} <= set(r.timing_ms)


def test_every_span_has_fields_and_valid_range():
    out = detect(f"aadhaar {make_aadhaar(1)} pan ABCPE1234F mail a@b.co", use_ner=False).spans
    for s in out:
        assert 0 <= s.confidence <= 1 and s.severity in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} and s.source == "rule"


def test_severity_comes_from_policy():
    assert one("PAN ABCPE1234F", "PAN").severity == "HIGH"
    assert one("a@b.co", "EMAIL").severity == "MEDIUM"
    assert one("IFSC HDFC0001234", "IFSC").severity == "LOW"


def test_cli_table_format():
    out = detect("PAN ABCPE1234F", use_ner=False)
    table = format_table("PAN ABCPE1234F", out.spans)
    assert "PAN" in table and "ABCPE1234F" in table and "conf" in table
    assert format_table("x", []) == "(no entities found)"


# ---- context words (CLAUDE.md list only) ------------------------------------------------
def test_word_demo_does_not_weaken_a_real_aadhaar() -> None:
    from app.detection import detect

    a = make_aadhaar(11)
    span = next(s for s in detect(f"let me demo this: my aadhaar is {a}").spans if s.type == "AADHAAR")
    assert span.confidence >= 0.85  # still BLOCKed by the default policy


def test_penalty_and_boost_words_follow_spec() -> None:
    from app.detection.context import adjust_confidence

    t = "sample aadhaar 1234"
    assert abs(adjust_confidence(t, 15, 19, 0.97) - 0.77) < 1e-9  # +0.10 boost, -0.30 penalty
    t = "mera bhai 1234"
    assert adjust_confidence(t, 10, 14, 0.55) == 0.55  # bare "mera" is not a boost word
