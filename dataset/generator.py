"""IndicPromptLeak generator: fake labelled prompts (English + Hinglish) with exact span offsets.

    backend\\.venv\\Scripts\\python.exe dataset\\generator.py            # writes train/val/test.jsonl

Only fake values are produced: Faker en_IN + the Indian name gazetteer for people, places and
companies; Aadhaar numbers that pass Verhoeff; PAN/GSTIN/IFSC/UPI/phone/vehicle in valid formats
(GSTIN with the correct check character); API keys in real prefix formats but random bodies.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import string
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app.detection.indian_ids import UPI_PSPS  # noqa: E402
from app.detection.validators import (  # noqa: E402
    PAN_HOLDER_TYPES,
    VEHICLE_STATE_CODES,
    gstin_check_char,
    verhoeff_valid,
)

SEED = 42
SPLIT_SIZES = {"train": 2000, "val": 300, "test": 500}
NEGATIVES = {"train": 400, "val": 60, "test": 100}  # of the sizes above
GAZETTEER = ROOT.parent / "backend" / "data" / "gazetteer"

# slot name -> entity type (slots not listed here map to themselves)
SLOT_TYPE = {"API_SECRET": "API_KEY"}
ENTITY_SLOTS = {
    "PERSON", "ORG", "LOCATION", "AADHAAR", "PAN", "GSTIN", "UPI_ID", "IFSC", "PHONE_IN",
    "VEHICLE_IN", "API_KEY", "API_SECRET", "PASSWORD", "EMAIL", "IP_ADDRESS",
}
_SLOT = re.compile(r"\{([A-Z0-9_]+)(?:#(\d))?\}")


def _read_lines(name: str) -> list[str]:
    return [x.strip() for x in (GAZETTEER / name).read_text(encoding="utf-8").splitlines() if x.strip()]


# ------------------------------------------------------------------------------ value factory
class Values:
    """One generator per slot type. All randomness flows through `self.rng` (reproducible)."""

    def __init__(self, rng: random.Random) -> None:
        from faker import Faker

        self.rng = rng
        self.fake = Faker("en_IN")
        self.fake.seed_instance(rng.randrange(2**31))
        self.first = _read_lines("indian_first_names.txt")
        self.sur = _read_lines("indian_surnames.txt")
        self.places = [p for p in _read_lines("indian_places.txt")]
        self.psps = list(UPI_PSPS)
        self.states = sorted(VEHICLE_STATE_CODES)
        self.makers: dict[str, Callable[[], str]] = {
            "PERSON": self.person, "ORG": self.org, "LOCATION": self.location,
            "AADHAAR": self.aadhaar, "PAN": self.pan, "GSTIN": self.gstin, "UPI_ID": self.upi,
            "IFSC": self.ifsc, "PHONE_IN": self.phone, "VEHICLE_IN": self.vehicle,
            "API_KEY": self.api_key, "API_SECRET": self.api_secret, "PASSWORD": self.password,
            "EMAIL": self.email, "IP_ADDRESS": self.ip,
            # decoys
            "ORDER_ID": self.order_id, "INVOICE_NO": self.invoice_no, "NUM12": self.num12,
            "TRACKING": self.tracking, "DUMMY_KEY": self.dummy_key, "VERSION4": self.version4,
            "TICKET": self.ticket, "COMMIT": self.commit, "PINCODE": self.pincode,
        }

    # -- helpers
    def _digits(self, n: int) -> str:
        return "".join(self.rng.choice(string.digits) for _ in range(n))

    def _letters(self, n: int, pool: str = string.ascii_uppercase) -> str:
        return "".join(self.rng.choice(pool) for _ in range(n))

    def _first_name(self) -> str:
        return self.rng.choice(self.first).title()

    # -- people, places, companies (gazetteer and Faker mixed 50/50)
    def person(self) -> str:
        r = self.rng
        if r.random() < 0.5:
            first, last = self._first_name(), r.choice(self.sur).title()
        else:
            first, last = self.fake.first_name(), self.fake.last_name()
        roll = r.random()
        name = first if roll < 0.30 else f"{first} {last}"
        if r.random() < 0.08:
            name = name.lower()  # informal Hinglish typing
        return name

    def org(self) -> str:
        r = self.rng
        industry = r.choice(["Textiles", "Traders", "Logistics", "Foods", "Infotech", "Pharma",
                             "Constructions", "Enterprises", "Motors", "Solutions", "Agro", "Steels"])
        suffix = r.choice(["Pvt Ltd", "Pvt. Ltd.", "Ltd", "LLP", "& Sons", "Industries", ""])
        base = r.choice(self.sur).title() if r.random() < 0.6 else self.fake.last_name()
        return " ".join(x for x in (base, industry, suffix) if x)

    def location(self) -> str:
        r = self.rng
        place = r.choice(self.places).title() if r.random() < 0.5 else self.fake.city()
        if r.random() < 0.06:
            place = place.lower()
        return place

    # -- Indian identifiers
    def aadhaar(self) -> str:
        r = self.rng
        body = str(r.randint(2, 9)) + self._digits(10)
        for c in "0123456789":
            if verhoeff_valid(body + c):
                digits = body + c
                break
        else:  # pragma: no cover - Verhoeff always has a check digit
            raise RuntimeError("no Verhoeff digit")
        roll = r.random()
        if roll < 0.45:
            return digits
        if roll < 0.90:
            return f"{digits[:4]} {digits[4:8]} {digits[8:]}"
        return f"{digits[:4]}-{digits[4:8]}-{digits[8:]}"

    def _pan_core(self) -> str:
        holder = self.rng.choice(sorted(PAN_HOLDER_TYPES))
        return self._letters(3) + holder + self._letters(1) + self._digits(4) + self._letters(1)

    def pan(self) -> str:
        pan = self._pan_core()
        return pan.lower() if self.rng.random() < 0.08 else pan

    def gstin(self) -> str:
        state = f"{self.rng.randint(1, 37):02d}"  # 01-37; code 38 (Ladakh) left out so seed 42 still reproduces the committed dataset
        body = state + self._pan_core() + self.rng.choice("123456789A") + "Z"
        return body + gstin_check_char(body)

    def upi(self) -> str:
        r = self.rng
        handle = r.choice([
            self.fake.first_name().lower() + self._digits(r.choice([0, 2, 3])),
            self._digits(10),
            self.fake.first_name().lower() + "." + self.fake.last_name().lower(),
        ])
        if r.random() < 0.08:  # PSPs outside our configurable list (honest recall test)
            psp = r.choice(["ptsbi", "axisb", "fbl", "okbizaxis", "pnb"])
        else:
            psp = r.choice(self.psps)
        return f"{handle}@{psp}"

    def ifsc(self) -> str:
        bank = self.rng.choice(["HDFC", "SBIN", "ICIC", "UTIB", "PUNB", "BARB", "KKBK", "YESB", "IDIB", "CNRB"])
        branch = self._digits(self.rng.choice([6, 5])) if self.rng.random() < 0.85 else self._letters(2, string.ascii_uppercase) + self._digits(4)
        code = bank + "0" + (branch + self._digits(1))[:6]
        return code.lower() if self.rng.random() < 0.05 else code

    def phone(self) -> str:
        r = self.rng
        ten = str(r.randint(6, 9)) + self._digits(9)
        fmt = r.choice(["plain", "plain", "plus91", "plus91d", "split", "zero", "ninety1"])
        return {
            "plain": ten, "plus91": f"+91 {ten[:5]} {ten[5:]}", "plus91d": f"+91-{ten}",
            "split": f"{ten[:5]} {ten[5:]}", "zero": f"0{ten}", "ninety1": f"91{ten}",
        }[fmt]

    def vehicle(self) -> str:
        r = self.rng
        state, rto, letters, num = r.choice(self.states), f"{r.randint(1, 99):02d}", self._letters(r.choice([1, 2])), self._digits(4)
        sep = r.choice(["", "", " ", "-"])
        value = f"{state}{sep}{rto}{sep}{letters}{sep}{num}"
        return value.lower() if r.random() < 0.05 else value

    # -- secrets
    def api_key(self) -> str:
        r = self.rng
        alnum = string.ascii_letters + string.digits
        kind = r.choice(["sk", "sk_ant", "akia", "aiza", "ghp", "xoxb"])
        if kind == "sk":
            return "sk-" + self._letters(r.choice([32, 48]), alnum)
        if kind == "sk_ant":
            return "sk-ant-api03-" + self._letters(40, alnum + "-_")
        if kind == "akia":
            return "AKIA" + self._letters(16, string.ascii_uppercase + string.digits)
        if kind == "aiza":
            return "AIza" + self._letters(35, alnum + "-_")
        if kind == "ghp":
            return "ghp_" + self._letters(36, alnum)
        return f"xoxb-{self._digits(11)}-{self._digits(12)}-{self._letters(24, alnum)}"

    def api_secret(self) -> str:
        return self._letters(self.rng.choice([32, 40]), string.ascii_letters + string.digits)

    def password(self) -> str:
        r = self.rng
        style = r.choice(["word_num", "leet", "random", "phrase"])
        if style == "word_num":
            return r.choice(["Rahul", "Priya", "Mumbai", "Shiva", "Laptop", "Cricket", "Welcome"]) + r.choice("@#_!") + self._digits(r.choice([3, 4]))
        if style == "leet":
            return r.choice(["Tr0ub4dor", "P@ssw0rd", "Adm1n", "Qwerty"]) + self._digits(2) + r.choice("!@#")
        if style == "phrase":
            return r.choice(["blue", "tiger", "chai", "monsoon"]) + "_" + r.choice(["river", "garden", "rocket", "mango"]) + self._digits(2)
        return self._letters(r.choice([9, 11]), string.ascii_letters + string.digits) + r.choice("!#%")

    # -- contact
    def email(self) -> str:
        r = self.rng
        first, last = self.fake.first_name().lower(), self.fake.last_name().lower()
        local = r.choice([f"{first}.{last}", f"{first}{last}{self._digits(2)}", f"{first}_{last}", f"{first}{self._digits(3)}"])
        domain = r.choice(["gmail.com", "gmail.com", "yahoo.co.in", "outlook.com", "rediffmail.com",
                           f"{r.choice(self.sur)}{r.choice(['tech', 'mart', 'corp'])}.in"])
        return f"{local}@{domain}"

    def ip(self) -> str:
        r = self.rng
        if r.random() < 0.08:
            return ":".join(f"{r.randrange(16**4):x}" for _ in range(8))
        kind = r.choice(["192.168", "10", "172.16", "public"])
        if kind == "192.168":
            return f"192.168.{r.randint(0, 255)}.{r.randint(1, 254)}"
        if kind == "10":
            return f"10.{r.randint(0, 255)}.{r.randint(0, 255)}.{r.randint(1, 254)}"
        if kind == "172.16":
            return f"172.{r.randint(16, 31)}.{r.randint(0, 255)}.{r.randint(1, 254)}"
        return f"{r.choice([13, 34, 52, 103, 157, 203])}.{r.randint(1, 254)}.{r.randint(1, 254)}.{r.randint(1, 254)}"

    # -- decoys (look-alikes that must NOT be flagged as sensitive)
    def order_id(self) -> str:
        r = self.rng
        return r.choice([f"OD{self._digits(12)}", f"ORD-{r.randint(2023, 2026)}-{self._digits(6)}", f"#{self._digits(8)}"])

    def invoice_no(self) -> str:
        return self.rng.choice([f"INV/2025-26/{self._digits(5)}", f"INV-{self._digits(6)}", f"BILL{self._digits(7)}"])

    def num12(self) -> str:
        """12 digits starting 2-9 that FAIL Verhoeff (so a format-only regex would match it)."""
        while True:
            n = str(self.rng.randint(2, 9)) + self._digits(11)
            if not verhoeff_valid(n):
                return n if self.rng.random() < 0.7 else f"{n[:4]} {n[4:8]} {n[8:]}"

    def tracking(self) -> str:
        return self.rng.choice([f"{self.rng.randint(1, 5)}{self._digits(9)}", f"1{self._digits(11)}", f"AWB{self._digits(9)}"])

    def dummy_key(self) -> str:
        return self.rng.choice(["sk-xxxxxxxxxxxxxxxxxxxx", "AKIAXXXXXXXXXXXXXXXX", "YOUR_API_KEY_HERE",
                                "sk-your-key-goes-here", "example_key_123", "ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"])

    def version4(self) -> str:
        r = self.rng
        return f"{r.randint(1, 9)}.{r.randint(0, 30)}.{r.randint(0, 20)}.{r.randint(0, 9)}"

    def ticket(self) -> str:
        return f"{self.rng.choice(['JIRA', 'BUG', 'OPS', 'DEV'])}-{self.rng.randint(100, 9999)}"

    def commit(self) -> str:
        return self._letters(7, "0123456789abcdef")

    def pincode(self) -> str:
        return str(self.rng.randint(1, 8)) + self._digits(5)


# ------------------------------------------------------------------------------ text noise
_AADHAAR_FORMS = ["aadhaar", "aadhar", "adhar", "aadhaar", "adhaar"]
_FILLERS_EN = ["", "", "", "Hi, ", "Please help: ", "Urgent - ", "Quick question. ", "Hello! "]
_FILLERS_HI = ["", "", "", "bhai ", "yaar ", "arre bhai, ", "please ", "sun na, "]
_SUFFIX_EN = ["", "", "", " Thanks!", " Be concise.", " Keep it short.", " Thank you."]
_SUFFIX_HI = ["", "", "", " jaldi karo", " thanks bhai", " please jaldi", " shukriya", " ek dum short me"]


def _noisy_literal(text: str, lang: str, rng: random.Random, case_mode: str) -> str:
    """Spelling variants and case changes on template text outside the slots."""
    text = re.sub(r"[Aa]adhaar", lambda m: (rng.choice(_AADHAAR_FORMS).title() if m.group()[0] == "A" else rng.choice(_AADHAAR_FORMS)), text)
    if lang == "hi":
        text = re.sub(r"\bhe\b", lambda m: rng.choice(["he", "he", "hai"]), text)
        text = re.sub(r"\bhai\b", lambda m: rng.choice(["hai", "hai", "he"]), text)
        text = re.sub(r"\bmera\b", lambda m: rng.choice(["mera", "mera", "mere"]) if rng.random() < 0.15 else m.group(), text)
    if case_mode == "lower":
        return text.lower()
    if case_mode == "upper":
        return text.upper()
    return text


@dataclass
class Prompt:
    id: str
    split: str
    lang: str
    scenario: str
    template_id: str
    text: str
    spans: list[dict[str, Any]]
    negative: bool
    meta: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(self.__dict__, ensure_ascii=False)


def render(template: str, lang: str, values: Values, rng: random.Random, negative: bool) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """Fill the slots and return (text, spans, noise info). Offsets are exact by construction."""
    case_roll = rng.random()
    case_mode = "lower" if case_roll < 0.12 else "upper" if case_roll < 0.16 else "keep"
    fillers, suffixes = (_FILLERS_EN, _SUFFIX_EN) if lang == "en" else (_FILLERS_HI, _SUFFIX_HI)
    prefix, suffix = rng.choice(fillers), rng.choice(suffixes)

    pieces: list[tuple[str, str | None, str | None]] = []  # (literal | value, slot type, None)
    pos, cache = 0, {}
    pieces.append((_noisy_literal(prefix, lang, rng, case_mode), None, None))
    for m in _SLOT.finditer(template):
        pieces.append((_noisy_literal(template[pos:m.start()], lang, rng, case_mode), None, None))
        name, idx = m.group(1), m.group(2) or "1"
        key = (name, idx)
        if key not in cache:
            for _ in range(20):  # a second slot of the same type must differ from the first
                v = values.makers[name]()
                if v not in {c for (n, _), c in cache.items() if n == name}:
                    break
            cache[key] = v
        pieces.append((cache[key], name, idx))
        pos = m.end()
    pieces.append((_noisy_literal(template[pos:] + suffix, lang, rng, case_mode), None, None))

    text, spans = "", []
    for value, slot, _ in pieces:
        if slot is not None and slot in ENTITY_SLOTS and not negative:
            spans.append({"start": len(text), "end": len(text) + len(value),
                          "type": SLOT_TYPE.get(slot, slot), "text": value})
        text += value
    # a sentence-initial capital when the literal was lowercase-cased is not worth fixing
    return text, spans, {"case": case_mode}


def load_templates() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    data = yaml.safe_load((ROOT / "templates.yaml").read_text(encoding="utf-8"))

    def expand(items: list[dict[str, str]], prefix: str) -> list[dict[str, str]]:
        out, counters = [], Counter()
        for it in items:
            counters[it["s"]] += 1
            tid = f"{it['s']}_{counters[it['s']]:02d}"
            for lang in ("en", "hi"):
                out.append({"id": f"{tid}_{lang}", "scenario": it["s"], "lang": lang, "text": it[lang]})
        return out

    return expand(data["positive"], "p"), expand(data["negative"], "n")


def generate(seed: int = SEED) -> dict[str, list[Prompt]]:
    rng = random.Random(seed)
    values = Values(random.Random(rng.randrange(2**31)))
    positives, negatives = load_templates()
    seen: set[str] = set()
    out: dict[str, list[Prompt]] = {}

    def make(split: str, pool: list[dict[str, str]], lang: str, n: int, negative: bool, counter: list[int]) -> list[Prompt]:
        items = [t for t in pool if t["lang"] == lang]
        made: list[Prompt] = []
        i = 0
        order = items[:]
        max_tries = 50 * n + 1000  # a pool with too few distinct outputs must fail, not hang
        while len(made) < n:
            if i >= max_tries:
                raise RuntimeError(f"{split}/{lang}: only {len(made)} unique prompts after {i} tries; "
                                   "add templates or lower the split size")
            if i % len(order) == 0:
                rng.shuffle(order)  # round robin over templates so every template gets used evenly
            tpl = order[i % len(order)]
            i += 1
            text, spans, meta = render(tpl["text"], lang, values, rng, negative)
            if text in seen:
                continue
            seen.add(text)
            counter[0] += 1
            made.append(Prompt(f"{split}-{counter[0]:05d}", split, lang, tpl["scenario"], tpl["id"], text, spans, negative, meta))
        return made

    for split, size in SPLIT_SIZES.items():
        n_neg = NEGATIVES[split]
        n_pos = size - n_neg
        counter = [0]
        prompts: list[Prompt] = []
        for lang in ("en", "hi"):
            prompts += make(split, positives, lang, n_pos // 2, False, counter)
            prompts += make(split, negatives, lang, n_neg // 2, True, counter)
        rng.shuffle(prompts)
        for k, p in enumerate(prompts, 1):
            p.id = f"{split}-{k:05d}"
        out[split] = prompts
    return out


def check(prompts: list[Prompt]) -> None:
    """Self-test: every span's text must equal text[start:end]; negatives have no spans."""
    for p in prompts:
        for s in p.spans:
            assert p.text[s["start"]:s["end"]] == s["text"], (p.id, s)
        assert not (p.negative and p.spans), p.id


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args()
    splits = generate(args.seed)
    stats: dict[str, Any] = {"seed": args.seed}
    for name, prompts in splits.items():
        check(prompts)
        (args.out / f"{name}.jsonl").write_text("\n".join(p.to_json() for p in prompts) + "\n", encoding="utf-8")
        types = Counter(s["type"] for p in prompts for s in p.spans)
        stats[name] = {
            "prompts": len(prompts), "negatives": sum(p.negative for p in prompts),
            "english": sum(p.lang == "en" for p in prompts), "hinglish": sum(p.lang == "hi" for p in prompts),
            "spans": sum(types.values()), "spans_by_type": dict(sorted(types.items())),
        }
        print(f"{name}: {len(prompts)} prompts, {sum(types.values())} spans, {stats[name]['negatives']} negatives")
    (args.out / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
