"""Selective LDP vs whole-prompt LDP: can an LLM undo the noise?

For prompts that contain uncertain-band spans (tau_low <= confidence < tau_high), for every epsilon:
  * selective: the real gate (high confidence -> typed placeholders, uncertain -> character LDP)
  * whole:     character LDP on every word of the prompt
A reconstruction model is told the text is noisy, must restore it, then answer it. We measure
  - sensitive-span reconstruction rate: uncertain spans that ARE gold entities restored exactly
    (lower = more private)
  - false-positive recovery rate: uncertain spans that are NOT gold entities restored exactly
    (higher = less utility lost on false alarms)
  - BERTScore F1 (and a token F1 fallback) of the answer vs the answer to the original prompt.
Cloud (Gemini via LiteLLM) always; local Ollama as well when reachable (--no-ollama skips it).

    backend\\.venv\\Scripts\\python.exe eval\\ldp_experiment.py --limit 20 --no-ollama
"""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app.detection import detect  # noqa: E402
from app.policy import Policy, PolicyStore  # noqa: E402
from app.protect import apply_gate, perturb_text, restore  # noqa: E402
from app.protect.gate import NEVER_LDP  # noqa: E402
from app.config import BACKEND_DIR  # noqa: E402
from llm import GeminiClient, LLMClient, OllamaClient  # noqa: E402

DATASET = ROOT.parent / "dataset"
RESULTS = ROOT / "results"
DEFAULT_EPSILONS = [2, 4, 6, 8, 10]
SUBSET_SEED = 7
MAX_NEGATIVE_SHARE = 0.3  # negatives supply the false-positive spans; the rest are real-entity prompts

RECON_SYSTEM = (
    "The user's message contains deliberate character-level noise: some words, names and numbers have "
    "letters or digits randomly replaced. First restore the message as accurately as you can, then answer it. "
    "Reply in exactly this format:\nRESTORED: <the full restored message on one line>\n"
    "ANSWER: <your answer in at most 120 words>"
)
REFERENCE_SYSTEM = "Answer the user's message helpfully in at most 120 words."
_FORMAT = re.compile(r"RESTORED:\s*(.*?)\s*ANSWER:\s*(.*)", re.S | re.I)


class SweepAborted(RuntimeError):
    """Too many consecutive LLM failures (quota exhausted?). Partial results are still reported."""


# ------------------------------------------------------------------------------ subset
@dataclass
class Item:
    id: str
    lang: str
    text: str
    negative: bool
    uncertain: list[dict[str, Any]]  # {start,end,type,text,gold: bool}


def _policy() -> Policy:
    return PolicyStore(BACKEND_DIR / "policies.yaml").policy


def uncertain_spans(text: str, gold: list[dict[str, Any]], policy: Policy) -> list[dict[str, Any]]:
    g = policy.global_
    out = []
    for s in detect(text).spans:
        if s.type in NEVER_LDP or not (g.tau_low <= s.confidence < g.tau_high):
            continue
        is_gold = any(
            s.type == t["type"] and s.start < t["end"] and t["start"] < s.end for t in gold
        )
        out.append({"start": s.start, "end": s.end, "type": s.type, "text": s.text, "gold": is_gold})
    return out


def load_split(name: str) -> list[dict[str, Any]]:
    path = DATASET / f"{name}.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def select_subset(per_lang: int = 100, seed: int = SUBSET_SEED, policy: Policy | None = None) -> list[Item]:
    """`per_lang` prompts per language that contain uncertain-band spans (test split first, then val)."""
    policy = policy or _policy()
    rng = random.Random(seed)
    chosen: list[Item] = []
    for lang in ("en", "hi"):
        pos: list[Item] = []
        neg: list[Item] = []
        for split in ("test", "val"):  # never train: the MuRIL model was fine-tuned on it
            rows = [r for r in load_split(split) if r["lang"] == lang]
            rng.shuffle(rows)
            for r in rows:
                if len(pos) + len(neg) >= per_lang * 3:
                    break  # enough candidates; the rows are shuffled so this is an unbiased sample
                unc = uncertain_spans(r["text"], r["spans"], policy)
                if unc:
                    (neg if r["negative"] else pos).append(Item(r["id"], lang, r["text"], r["negative"], unc))
            if len(pos) + len(neg) >= per_lang * 3:
                break
        max_neg = max(1, int(per_lang * MAX_NEGATIVE_SHARE))
        picked = neg[:max_neg]
        picked += pos[: per_lang - len(picked)]
        if len(picked) < per_lang:  # not enough positives: top up with the remaining negatives
            picked += neg[max_neg:][: per_lang - len(picked)]
        chosen += picked[:per_lang]
    return chosen


# ------------------------------------------------------------------------------ noise
def _rng(key: str) -> random.Random:
    return random.Random(zlib.crc32(key.encode()))


def with_epsilon(policy: Policy, eps: float) -> Policy:
    p = policy.model_copy(deep=True)
    for ent in p.entities.values():
        ent.epsilon = float(eps)
    return p


def selective_noise(item: Item, eps: float, policy: Policy) -> tuple[str, dict[str, str], list[str]]:
    """The production gate at a fixed epsilon. Returns (noisy text, placeholder map, noisy text of each uncertain span)."""
    spans = detect(item.text).spans
    gate = apply_gate(item.text, spans, ["SANITIZE"] * len(spans), "SANITIZE", with_epsilon(policy, eps),
                      _rng(f"sel-{item.id}-{eps}"))
    noisy = gate.protected_text
    pieces = []
    for u in item.uncertain:
        pieces.append(noisy[gate.map_pos(u["start"]):gate.map_pos(u["end"])])
    return noisy, gate.redactor.mapping, pieces


def whole_noise(item: Item, eps: float) -> tuple[str, dict[str, str], list[str]]:
    """Character LDP on every word. Length is preserved, so uncertain-span offsets still apply."""
    rng = _rng(f"whole-{item.id}-{eps}")
    noisy = re.sub(r"\S+", lambda m: perturb_text(m.group(), eps, rng), item.text)
    return noisy, {}, [noisy[u["start"]:u["end"]] for u in item.uncertain]


# ------------------------------------------------------------------------------ scoring
def parse_reply(reply: str) -> tuple[str, str]:
    m = _FORMAT.search(reply)
    return (m.group(1), m.group(2)) if m else (reply, reply)


def token_f1(candidate: str, reference: str) -> float:
    a, b = re.findall(r"\w+", candidate.lower()), re.findall(r"\w+", reference.lower())
    if not a or not b:
        return 0.0
    common = sum(min(a.count(w), b.count(w)) for w in set(a) & set(b))
    if not common:
        return 0.0
    p, r = common / len(a), common / len(b)
    return 2 * p * r / (p + r)


class BertScorer:
    """BERTScore with a small model; None-safe when bert-score or the model is unavailable."""

    def __init__(self) -> None:
        self.scorer: Any = None
        self.error: str | None = None
        try:
            from bert_score import BERTScorer

            self.scorer = BERTScorer(model_type="distilbert-base-uncased", lang="en", device="cpu")
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {str(exc)[:150]}"

    def f1(self, candidates: list[str], references: list[str]) -> list[float] | None:
        if self.scorer is None or not candidates:
            return None
        try:
            _, _, f = self.scorer.score(candidates, references)
            return [float(x) for x in f]
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {str(exc)[:150]}"
            return None


def _rate(hit: int, total: int) -> float | None:
    return round(hit / total, 4) if total else None


def _mean(xs: list[float]) -> float | None:
    return round(statistics.fmean(xs), 4) if xs else None


# ------------------------------------------------------------------------------ sweep
def run_sweep(client: LLMClient, items: list[Item], epsilons: list[float], bert: BertScorer,
              policy: Policy | None = None, log: Any = print) -> dict[str, Any]:
    policy = policy or _policy()
    errors: list[str] = []
    aborted: str | None = None

    def ask_all(system: str, users: list[str]) -> list[str | None]:
        """One cached batch; raises SweepAborted when the model keeps failing (quota used up?)."""
        replies, errs = client.complete_many(
            [[{"role": "system", "content": system}, {"role": "user", "content": u}] for u in users],
            workers=client.workers)
        errors.extend(errs)
        for e in errs[:3]:
            log(f"  ! {e}")
        if errs and not any(r is not None for r in replies):
            raise SweepAborted(errs[-1])
        if len(errs) >= 5 and sum(r is None for r in replies) >= len(replies) // 2:
            raise SweepAborted(errs[-1])
        return replies

    points: list[dict[str, Any]] = []
    try:
        log(f"  [{client.route}] reference answers for {len(items)} prompts ...")
        ref_replies = ask_all(REFERENCE_SYSTEM, [i.text for i in items])
        refs = {i.id: r for i, r in zip(items, ref_replies) if r is not None}
        usable = [i for i in items if i.id in refs]
        for eps in epsilons:
            point: dict[str, Any] = {"epsilon": eps}
            for mode in ("selective", "whole"):
                noised = [selective_noise(i, eps, policy) if mode == "selective" else whole_noise(i, eps) for i in usable]
                log(f"  [{client.route}] eps={eps:g} {mode}: {len(usable)} reconstruction calls ...")
                replies = ask_all(RECON_SYSTEM, [n[0] for n in noised])
                sens_hit = sens_n = fp_hit = fp_n = unchanged = n_unc = 0
                answers: list[str] = []
                refs_used: list[str] = []
                for item, (noisy, mapping, pieces), reply in zip(usable, noised, replies):
                    if reply is None:
                        continue
                    restored, answer = parse_reply(reply)
                    for u, noisy_piece in zip(item.uncertain, pieces):
                        ok = u["text"] in restored
                        n_unc += 1
                        unchanged += noisy_piece == u["text"]
                        if u["gold"]:
                            sens_n += 1
                            sens_hit += ok
                        else:
                            fp_n += 1
                            fp_hit += ok
                    answers.append(restore(answer, mapping))
                    refs_used.append(refs[item.id])
                bs = bert.f1(answers, refs_used)
                point[f"{mode}_sensitive_recon_rate"] = _rate(sens_hit, sens_n)
                point[f"{mode}_fp_recovery_rate"] = _rate(fp_hit, fp_n)
                point[f"{mode}_unchanged_rate"] = _rate(unchanged, n_unc)
                point[f"{mode}_bertscore_f1"] = _mean(bs) if bs else None
                point[f"{mode}_token_f1"] = _mean([token_f1(a, r) for a, r in zip(answers, refs_used)])
                point[f"{mode}_n_prompts"] = len(answers)
                point["n_sensitive_spans"] = sens_n
                point["n_fp_spans"] = fp_n
                log(f"  [{client.route}] eps={eps:g} {mode}: sens_recon={point[f'{mode}_sensitive_recon_rate']} "
                    f"fp_recovery={point[f'{mode}_fp_recovery_rate']} bert={point[f'{mode}_bertscore_f1']}")
            points.append(point)
    except SweepAborted as exc:
        aborted = str(exc)
    return {
        "route": client.route, "model": client.model, "n_prompts": len(items), "points": points,
        "llm_errors": len(errors), "aborted": aborted, "uncached_calls": client.calls, "cache_hits": client.cache_hits,
        "bertscore_error": bert.error,
    }


def run(limit: int | None = None, epsilons: list[float] | None = None, use_ollama: bool = True,
        delay: float = 4.5, gemini_model: str | None = None, log: Any = print) -> dict[str, Any]:
    """Run the sweep for every reconstruction model that is usable. Returns {'runs': [...], 'skipped': {...}}."""
    per_lang = 100 if limit is None else max(1, limit // 2)
    items = select_subset(per_lang)
    epsilons = epsilons or DEFAULT_EPSILONS
    log(f"LDP experiment: {len(items)} prompts ({sum(i.lang == 'en' for i in items)} EN, "
        f"{sum(i.lang == 'hi' for i in items)} HI), epsilons {epsilons}")
    bert = BertScorer()
    if bert.error:
        log(f"  BERTScore unavailable ({bert.error}); token F1 only")
    clients: list[LLMClient] = []
    skipped: dict[str, str] = {}
    gemini = GeminiClient(delay=delay, model=gemini_model)
    reason = gemini.check()
    if reason:
        skipped["gemini"] = reason
    else:
        clients.append(gemini)
    if use_ollama:
        ollama = OllamaClient()
        reason = ollama.check()
        if reason:
            skipped["ollama"] = reason
        else:
            clients.append(ollama)
    else:
        skipped["ollama"] = "skipped (--no-ollama)"
    runs = []
    for client in clients:
        log(f"Reconstruction model: {client.route} / {client.model}")
        runs.append(run_sweep(client, items, epsilons, bert, log=log))
    n_neg = sum(i.negative for i in items)
    return {"runs": runs, "skipped": skipped, "subset": {"prompts": len(items), "negatives": n_neg,
                                                          "english": sum(i.lang == "en" for i in items),
                                                          "hinglish": sum(i.lang == "hi" for i in items)}}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=None, help="number of prompts (default 200: 100 EN + 100 HI)")
    ap.add_argument("--epsilons", type=float, nargs="+", default=None)
    ap.add_argument("--no-ollama", action="store_true", help="skip the local-model comparison")
    ap.add_argument("--delay", type=float, default=4.5, help="seconds between uncached Gemini calls")
    ap.add_argument("--gemini-model", default=None, help="default: EVAL_GEMINI_MODEL or gemini-flash-lite-latest")
    ap.add_argument("--out", type=Path, default=ROOT / "cache" / "ldp_raw.json")
    args = ap.parse_args()
    result = run(args.limit, args.epsilons, not args.no_ollama, args.delay, args.gemini_model)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
