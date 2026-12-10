# PromptGate: project data sheet (for the research paper and the project report)

One file with every number, parameter and design choice worth citing: evaluation scores, dataset statistics,
model-training settings, the algorithm constants, runtime performance and the tech stack (what each part does and
why it was chosen).

> **Status of the numbers (read this first).**
> The detection scores in section 2 come from a **full run on all 500 prompts of the IndicPromptLeak test split**
> (`eval\run_all.py --skip-ldp`, run on 2026-12-10, 07:20 UTC, 599 s total). They are still labelled **PRELIMINARY** because the test split
> has **not yet been hand-verified** by two people (`dataset\verify_tool.py`). Final paper numbers must be regenerated
> after verification (`eval\run_all.py` automatically uses `dataset\test.verified.jsonl` once it exists).
> The LDP experiment (section 3) is from the earlier **quick** run (20 prompts, ε ∈ {2, 6}); the full sweep
> (200 prompts, ε ∈ {2, 4, 6, 8, 10}) still has to be run (it makes ~2,200 Gemini calls, so it takes hours on the free tier).

Contents
1. [Project at a glance](#1-project-at-a-glance)
2. [Detection results (test split, 500 prompts)](#2-detection-results-test-split-500-prompts)
3. [Selective vs whole-prompt LDP](#3-selective-vs-whole-prompt-ldp)
4. [Runtime performance](#4-runtime-performance)
5. [Dataset: IndicPromptLeak](#5-dataset-indicpromptleak)
6. [Model training: fine-tuned MuRIL NER](#6-model-training-fine-tuned-muril-ner)
7. [System parameters (detection, risk, policy, protection, routing)](#7-system-parameters)
8. [Evaluation methodology](#8-evaluation-methodology)
9. [Tech stack: what each part does and why it was chosen](#9-tech-stack)
10. [Software quality and testing](#10-software-quality-and-testing)
11. [Limitations and threats to validity](#11-limitations-and-threats-to-validity)
12. [How to reproduce every number](#12-how-to-reproduce-every-number)

---

## 1. Project at a glance

| Item | Value |
|---|---|
| Name | PromptGate: a privacy middleware between users and cloud LLMs, built for Indian data and Hinglish |
| Institution | VIT Pune, CSE-AI (team of 4) |
| Problem | People paste Aadhaar, PAN, UPI IDs, phone numbers, passwords and API keys into cloud chatbots; existing PII tools (Presidio, LLM Guard) are built for Western identifiers and English only |
| Core idea | Scan every prompt **locally**, score the risk, apply a YAML policy (ALLOW / SANITIZE / PRIVATE_ROUTE / BLOCK), protect the text (typed redaction + **confidence-gated selective local differential privacy**), route it (cloud Gemini or local Ollama), restore placeholders in the reply, log metadata only |
| Entity types | 14: AADHAAR, PAN, GSTIN, UPI_ID, IFSC, PHONE_IN, VEHICLE_IN, API_KEY, PASSWORD, EMAIL, IP_ADDRESS, PERSON, ORG, LOCATION |
| Languages | English and romanised Hinglish (Hindi written in Latin script, mixed with English) |
| Contributions | (1) Indian-identifier detectors with real checksum/format validation; (2) a fine-tuned, temperature-calibrated MuRIL NER for Hinglish names; (3) confidence-gated *selective* LDP that perturbs only uncertain spans; (4) policy-driven routing incl. a private local-model route; (5) **IndicPromptLeak**, a 2,800-prompt English/Hinglish benchmark with exact character-offset labels |
| Headline result (test, 500 prompts) | PromptGate + MuRIL: **F1 0.974** (P 0.977, R 0.972), leak rate **0.111**, FPR 0.14; vs Presidio F1 0.394 / leak 0.393 and LLM Guard F1 0.386 / leak 0.613. Hinglish F1 0.975 vs Presidio 0.310 |
| Runs on | A normal Windows laptop, CPU only, free tools and free-tier APIs only |

---

## 2. Detection results (test split, 500 prompts)

Test split: **500 prompts** (250 English, 250 Hinglish; 100 negatives), **983 gold spans**, dataset seed 42.
Source: `eval/results/results.md` and `eval/results/*.json`. *Exact* = same start, end and type; *partial* = same type
and any overlap. Latency here is per prompt inside the evaluation process (CPU, Intel i5-1235U laptop).

### 2.1 Headline numbers (for the abstract)

| Claim | Number |
|---|---|
| PromptGate (MuRIL) exact-match F1, all 14 types | **0.974** (P 0.977, R 0.972); partial F1 0.983 |
| PromptGate (MuRIL) Hinglish F1 / English F1 | **0.975** / 0.973 (no Hinglish penalty) |
| Best baseline F1 (Presidio + Indian regex) | 0.538: PromptGate is **+0.436 F1** (≈ 1.8× better) |
| Leak rate: PromptGate (MuRIL) vs Presidio vs LLM Guard | **0.111** vs 0.393 vs 0.613 (3.5× / 5.5× fewer leaked values) |
| Where PromptGate's remaining leak comes from | LOCATION (90 of 983 gold spans) is deliberately ALLOWed by the default policy, so up to 0.092 of the 0.111 leak rate is by design; at least 0.019 comes from missed spans of other types |
| False-positive rate on negatives: PromptGate (MuRIL) vs Presidio | 0.14 vs 0.62 |
| MuRIL vs spaCy NER inside PromptGate | F1 0.800 → **0.974**; PERSON 0.668 → 0.998, ORG 0.474 → 0.990, LOCATION 0.630 → 1.000 |
| Selective LDP vs no protection for uncertain spans | leak 0.125 vs 0.338 (same detections, spaCy variant) |
| Policy decisions on the 500 test prompts (spaCy variant) | SANITIZE 308 · ALLOW 78 · BLOCK 84 · PRIVATE_ROUTE 30 |

### 2.2 Table 1: PromptGate vs baselines

| System | P (exact) | R (exact) | F1 (exact) | F1 (partial) | Leak rate | Prompt leak rate | FPR (neg.) | FP spans / negative | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| **PromptGate (MuRIL + gazetteer)** | **0.977** | **0.972** | **0.974** | **0.983** | **0.111** | 0.270 | 0.140 | 0.14 | 188.0 | 467.7 |
| PromptGate (spaCy + gazetteer) | 0.793 | 0.808 | 0.800 | 0.841 | 0.125 | 0.270 | 0.200 | 0.24 | 38.9 | 62.2 |
| Presidio (default) | 0.356 | 0.442 | 0.394 | 0.426 | 0.393 | 0.705 | 0.620 | 1.30 | 28.2 | 56.6 |
| Presidio + Indian regex (no validation) | 0.473 | 0.625 | 0.538 | 0.568 | 0.266 | 0.510 | 0.650 | 1.35 | 39.7 | 69.4 |
| LLM Guard (Anonymize) | 0.635 | 0.278 | 0.386 | 0.524 | 0.613 | 0.908 | 0.160 | 0.16 | 295.4 | 680.6 |

### 2.3 Table 2: Ablations

| System | P (exact) | R (exact) | F1 (exact) | F1 (partial) | Leak rate | Prompt leak rate | FPR (neg.) | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| PromptGate full (MuRIL) | 0.977 | 0.972 | 0.974 | 0.983 | 0.111 | 0.270 | 0.140 | 188.0 | 467.7 |
| PromptGate full (spaCy) | 0.793 | 0.808 | 0.800 | 0.841 | 0.125 | 0.270 | 0.200 | 38.9 | 62.2 |
| Regex only (no validation) | 0.946 | 0.536 | 0.684 | 0.695 | 0.456 | 0.690 | 0.220 | 0.5 | 0.8 |
| Regex + validation | 0.968 | 0.527 | 0.682 | 0.693 | 0.465 | 0.705 | **0.090** | 0.7 | 1.2 |
| NER only (spaCy + gazetteer) | 0.477 | 0.267 | 0.342 | 0.390 | 0.602 | 0.925 | 0.150 | 26.3 | 36.3 |
| NER only (MuRIL + gazetteer) | 0.993 | 0.435 | 0.605 | 0.607 | 0.561 | 0.895 | **0.000** | 193.0 | 423.0 |
| Regex + validation + spaCy (no gazetteer) | 0.688 | 0.727 | 0.707 | 0.756 | 0.113 | 0.235 | 0.230 | 23.4 | 34.2 |
| PromptGate (spaCy): uncertain band **redacted** | 0.793 | 0.808 | 0.800 | 0.841 | 0.125 | 0.270 | 0.200 | 21.3 | 30.1 |
| PromptGate (spaCy): uncertain band **unchanged** | 0.793 | 0.808 | 0.800 | 0.841 | 0.338 | 0.525 | 0.200 | 34.3 | 47.1 |

How to read the ablations:
- **Validation** (Verhoeff, GSTIN check character, PAN holder type…) cuts the false-positive rate on hard negatives from
  0.22 to 0.09 at the same recall: look-alike order numbers stop being flagged.
- **Rules alone** reach only R 0.53 (they cannot find names/places); **NER alone** only finds names. Combining both is
  what gives F1 0.80 (spaCy) / 0.97 (MuRIL).
- The three spaCy PromptGate rows detect identically and differ only in how the uncertain band (0.40 ≤ c < 0.85) is
  treated: unchanged → leak 0.338, selective LDP / redaction → 0.125. LDP gets the same leak reduction as redaction
  on exact values while keeping some readability for false alarms (section 3).

### 2.4 Table 2b: NER backend (exact-match F1)

| System | NER | PERSON | ORG | LOCATION | All types | English | Hinglish |
|---|---|---|---|---|---|---|---|
| PromptGate full | spaCy | 0.668 | 0.474 | 0.630 | 0.800 | 0.792 | 0.809 |
| PromptGate full | **MuRIL** | **0.998** | **0.990** | **1.000** | **0.974** | **0.973** | **0.975** |
| NER only | spaCy | 0.629 | 0.358 | 0.623 | 0.342 | 0.343 | 0.341 |
| NER only | MuRIL | 0.996 | 0.990 | 0.995 | 0.605 | 0.605 | 0.606 |

### 2.5 Table 3: English vs Hinglish (exact F1, partial in brackets)

| System | English | Hinglish | Gap (EN − HI) |
|---|---|---|---|
| PromptGate (MuRIL) | 0.973 (0.981) | 0.975 (0.986) | −0.002 |
| PromptGate (spaCy) | 0.792 (0.824) | 0.809 (0.858) | −0.017 |
| Presidio (default) | 0.518 (0.530) | 0.310 (0.355) | **+0.208** |
| Presidio + Indian regex | 0.686 (0.697) | 0.435 (0.478) | **+0.251** |
| LLM Guard | 0.429 (0.546) | 0.343 (0.501) | +0.086 |
| Regex only (no validation) | 0.686 (0.696) | 0.683 (0.694) | +0.003 |
| Regex + validation | 0.684 (0.695) | 0.681 (0.691) | +0.003 |
| NER only (spaCy + gazetteer) | 0.343 (0.374) | 0.341 (0.408) | +0.002 |
| NER only (MuRIL + gazetteer) | 0.605 (0.605) | 0.606 (0.609) | −0.001 |
| Regex + validation + spaCy | 0.718 (0.746) | 0.696 (0.766) | +0.022 |

The baselines lose 0.09–0.25 F1 on Hinglish; PromptGate does not.

### 2.6 Table 4: per entity type, PromptGate (spaCy) with support

| Entity | P | R | F1 (exact) | F1 (partial) | Support (test) |
|---|---|---|---|---|---|
| AADHAAR | 0.942 | 1.000 | 0.970 | 0.970 | 49 |
| API_KEY | 0.867 | 0.812 | 0.839 | 0.903 | 32 |
| EMAIL | 1.000 | 1.000 | 1.000 | 1.000 | 93 |
| GSTIN | 1.000 | 1.000 | 1.000 | 1.000 | 43 |
| IFSC | 1.000 | 1.000 | 1.000 | 1.000 | 37 |
| IP_ADDRESS | 0.780 | 1.000 | 0.877 | 0.877 | 32 |
| LOCATION | 0.693 | 0.578 | 0.630 | 0.630 | 90 |
| ORG | 0.403 | 0.577 | 0.474 | 0.577 | 104 |
| PAN | 1.000 | 1.000 | 1.000 | 1.000 | 57 |
| PASSWORD | 0.800 | 0.615 | 0.696 | 0.870 | 39 |
| PERSON | 0.680 | 0.657 | 0.668 | 0.750 | 236 |
| PHONE_IN | 1.000 | 1.000 | 1.000 | 1.000 | 82 |
| UPI_ID | 1.000 | 0.894 | 0.944 | 0.944 | 47 |
| VEHICLE_IN | 1.000 | 1.000 | 1.000 | 1.000 | 42 |

With MuRIL the rule-based rows are identical and PERSON / ORG / LOCATION become 1.00 / 0.99 / 1.00.
Weakest remaining types: **PASSWORD** (F1 0.70: boundary errors on natural phrasings, partial F1 0.87),
**API_KEY** (0.84: generic high-entropy secrets) and **IP_ADDRESS** (0.88: version-number look-alikes).

### 2.7 F1 (exact) per entity type, all systems

| System | AADHAAR | API_KEY | EMAIL | GSTIN | IFSC | IP | LOC | ORG | PAN | PASSWORD | PERSON | PHONE | UPI | VEHICLE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PromptGate (MuRIL) | 0.97 | 0.84 | 1.00 | 1.00 | 1.00 | 0.88 | 1.00 | 0.99 | 1.00 | 0.70 | 1.00 | 1.00 | 0.94 | 1.00 |
| PromptGate (spaCy) | 0.97 | 0.84 | 1.00 | 1.00 | 1.00 | 0.88 | 0.63 | 0.47 | 1.00 | 0.70 | 0.67 | 1.00 | 0.94 | 1.00 |
| Presidio (default) | 0.47 | 0.00 | 1.00 | 0.00 | 0.00 | 0.88 | 0.16 | 0.00 | 0.47 | 0.00 | 0.28 | 0.84 | 0.00 | 0.60 |
| Presidio + Indian regex | 0.78 | 0.00 | 1.00 | 1.00 | 1.00 | 0.88 | 0.16 | 0.00 | 0.68 | 0.00 | 0.29 | 0.89 | 0.94 | 1.00 |
| LLM Guard (Anonymize) | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 0.88 | 0.00 | 0.00 | 0.00 | 0.00 | 0.39 | 0.79 | 0.00 | 0.00 |
| Regex only (no validation) | 0.95 | 0.76 | 1.00 | 1.00 | 1.00 | 0.88 | 0.00 | 0.00 | 1.00 | 0.70 | 0.00 | 1.00 | 0.94 | 1.00 |
| Regex + validation | 1.00 | 0.87 | 1.00 | 1.00 | 1.00 | 0.88 | 0.00 | 0.00 | 1.00 | 0.70 | 0.00 | 1.00 | 0.94 | 0.88 |
| NER only (spaCy + gazetteer) | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.62 | 0.36 | 0.00 | 0.00 | 0.63 | 0.00 | 0.00 | 0.00 |
| NER only (MuRIL + gazetteer) | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.99 | 0.99 | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 0.00 |
| Regex + validation + spaCy | 1.00 | 0.87 | 1.00 | 1.00 | 1.00 | 0.88 | 0.29 | 0.35 | 1.00 | 0.70 | 0.51 | 1.00 | 0.94 | 0.88 |

### 2.8 Earlier preliminary run (for reference only)
The first quick run (2026-12-09, 50 test prompts, 97 gold spans, spaCy only, before the context-word fixes) gave
PromptGate F1 0.784 / leak 0.072, Presidio 0.388, Presidio + Indian regex 0.517, LLM Guard 0.400. Superseded by the
full run above.

---

## 3. Selective vs whole-prompt LDP

Question: when uncertain spans are perturbed with character-level LDP, can an LLM *undo* the noise, and how much answer
quality is kept? **Selective** = the real PromptGate gate (confident spans → placeholders, uncertain spans → LDP only
there). **Whole** = character LDP on every word of the prompt (the naive baseline).

Run: quick mode, 20 prompts with uncertain-band spans (10 English, 10 Hinglish; 2 negatives supply the false-positive
spans), n = 8 sensitive and 22 false-positive uncertain spans, 0 LLM errors.

Metrics: *Sensitive reconstruction* = share of uncertain spans that really are entities which the model restored exactly
(**lower = more private**). *FP recovery* = share of false-alarm (non-sensitive) uncertain spans restored exactly
(**higher = less utility lost**). *BERTScore F1* / *token F1* = the answer to the protected prompt vs the answer to the
original prompt (higher = more useful).

**Reconstruction model: Gemini (`gemini-flash-lite-latest`, cloud)**

| ε | Sens. recon. selective | Sens. recon. whole | FP recovery selective | FP recovery whole | BERTScore selective | BERTScore whole | Token F1 selective | Token F1 whole |
|---|---|---|---|---|---|---|---|---|
| 2 | 0.000 | 0.000 | 0.682 | 0.000 | 0.842 | 0.675 | 0.484 | 0.120 |
| 6 | 0.750 | 0.750 | 0.909 | 0.864 | 0.854 | 0.820 | 0.514 | 0.426 |

**Reconstruction model: Ollama (`qwen2.5:3b`, local)**

| ε | Sens. recon. selective | Sens. recon. whole | FP recovery selective | FP recovery whole | BERTScore selective | BERTScore whole | Token F1 selective | Token F1 whole |
|---|---|---|---|---|---|---|---|---|
| 2 | 0.000 | 0.000 | 0.364 | 0.000 | 0.780 | 0.708 | 0.278 | 0.132 |
| 6 | 0.625 | 0.250 | 0.682 | 0.636 | 0.806 | 0.795 | 0.350 | 0.303 |

Take-aways (preliminary, small n):
- At **ε = 2**, no sensitive uncertain span was reconstructed by either model (0 %), while selective LDP kept far more
  answer quality than whole-prompt LDP (BERTScore 0.842 vs 0.675 on Gemini; token F1 0.484 vs 0.120).
- Selective LDP lets the model recover most **false alarms** (68 % on Gemini at ε = 2, vs 0 % for whole-prompt LDP),
  so false positives cost little utility.
- At **ε = 6** the noise is too weak (keep probability 0.87–0.98 per character, see 7.5): 75 % of sensitive spans were
  reconstructed. The privacy/utility sweet spot is around ε ≈ 2 (the default policy uses ε = 1.0).

---

## 4. Runtime performance

Machine: Intel Core i5-1235U (12th gen, 10 cores / 12 threads, laptop), 15.6 GB RAM, Windows 11, **CPU only**.

| Measurement | Value |
|---|---|
| Detection latency, PromptGate (spaCy), harness, 500 prompts | median **38.9 ms**, p95 62.2 ms |
| Detection latency, PromptGate (MuRIL), harness, 500 prompts | median **188 ms**, p95 468 ms |
| Rules only (regex + validation) | median **0.7 ms**, p95 1.2 ms |
| Presidio / LLM Guard (same harness) | 28.2 ms / 295.4 ms median |
| Live API `/v1/scan`, MuRIL, 59-char prompt (30 runs) | server median 155 ms, p95 341 ms |
| Live API `/v1/scan`, MuRIL, 134-char Hinglish payment prompt | server median 295 ms, p95 418 ms |
| Live API `/v1/scan`, MuRIL, ~1,300-char prompt | server median 1.66 s, p95 2.33 s |
| Start-up warm-up scan (models already loaded) | 288 ms |
| First scan after start | ≈ 100–300 ms (warm-up removes the cold start) |
| Cloud LLM (Gemini Flash-Lite) reply | ≈ 1–5 s |
| Local LLM (Ollama, Qwen2.5 3B, CPU) reply | ≈ 12–25 s (capped at 220 new tokens; model kept loaded 30 min) |
| Model sizes | MuRIL NER 474 MB (fp16 on disk) · spaCy `en_core_web_sm` ≈ 12 MB · Qwen2.5 3B ≈ 1.9 GB |

Note: all latency numbers were measured while another, unrelated process kept the CPU at 100 %, so they are an upper
bound; re-measure on an idle machine for the final report. The spaCy configuration is the choice for low-latency
deployments; MuRIL trades ~150 ms per prompt for +0.17 F1.

---

## 5. Dataset: IndicPromptLeak

Synthetic, fully fake prompts with exact character-offset labels. **No real personal data**: names, places and
companies come from Faker `en_IN` and the project gazetteer; Aadhaar numbers pass Verhoeff; GSTINs carry a correct
check character; PAN/IFSC/UPI/phone/vehicle values have the correct format; API keys have real prefixes and random bodies.

### 5.1 Size and splits (generator seed 42)

| Split | Prompts | English | Hinglish | Negatives (no sensitive data) | Gold spans |
|---|---|---|---|---|---|
| train | 2,000 | 1,000 | 1,000 | 400 | 3,936 |
| val | 300 | 150 | 150 | 60 | 586 |
| test | 500 | 250 | 250 | 100 | 983 |
| **total** | **2,800** | **1,400** | **1,400** | **560** | **5,505** |

### 5.2 Gold spans per entity type

| Entity | train | val | test | total |
|---|---|---|---|---|
| PERSON | 946 | 138 | 236 | 1,320 |
| ORG | 416 | 59 | 104 | 579 |
| EMAIL | 380 | 56 | 93 | 529 |
| LOCATION | 378 | 54 | 90 | 522 |
| PHONE_IN | 318 | 48 | 82 | 448 |
| PAN | 233 | 34 | 57 | 324 |
| AADHAAR | 191 | 27 | 49 | 267 |
| UPI_ID | 189 | 32 | 47 | 268 |
| VEHICLE_IN | 172 | 23 | 42 | 237 |
| GSTIN | 167 | 26 | 43 | 236 |
| IFSC | 148 | 23 | 37 | 208 |
| PASSWORD | 148 | 26 | 39 | 213 |
| IP_ADDRESS | 126 | 21 | 32 | 179 |
| API_KEY | 124 | 19 | 32 | 175 |
| **total** | **3,936** | **586** | **983** | **5,505** |

### 5.3 Templates

| Item | Value |
|---|---|
| Positive templates | 76 situations × 2 languages (English, Hinglish) = **152** |
| Scenarios | banking 13, coding 13, HR 13, support 13, business 12, personal 12 |
| Negative templates | 20 × 2 languages = **40** |
| Record format | `{id, split, lang: en/hi, scenario, template_id, text, spans:[{start,end,type,text}], negative, meta}` |

### 5.4 Realism noise added by the generator
Aadhaar spelling variants (aadhaar / aadhar / adhar); lower- and UPPER-case text; informal Hinglish spelling
(he/hai, mera/mere); filler words; grouped or ungrouped digits; spaced/hyphenated phones and vehicle numbers;
lowercase PAN/IFSC; UPI handles **outside** the configured PSP list (so recall is not artificially perfect).

### 5.5 Hard negatives
Order and invoice numbers, 12-digit numbers that **fail** Verhoeff, dummy API keys, version numbers that look like
IPv4 addresses, courier tracking numbers, "pan" the cooking utensil.

### 5.6 Hand verification (planned, required for final numbers)
`dataset\verify_tool.py` exports the test split for **two independent checkers**, imports their verdicts, reports
**Cohen's kappa** (span verdicts and the "has missing spans" flag) and writes `test.verified.jsonl` plus a
disagreement list. Not yet done.

---

## 6. Model training: fine-tuned MuRIL NER

Notebook: `notebooks/muril_ner_finetune.ipynb` (Google Colab, free T4 GPU). Output: `backend/models/muril-ner/`.

### 6.1 Model

| Item | Value |
|---|---|
| Base model | `google/muril-base-cased` (BERT-base pre-trained by Google on 17 Indian languages **plus their transliterated/romanised forms**) |
| Architecture | `BertForTokenClassification`: 12 layers, hidden size 768, 12 attention heads, FFN 3,072, vocab 197,285 WordPieces |
| Labels (BIO, 7) | O, B-PERSON, I-PERSON, B-ORG, I-ORG, B-LOCATION, I-LOCATION |
| Saved size | 474 MB (`model.safetensors`, float16); converted to float32 on load (CPU) |
| Library versions | transformers 4.51.3 (pinned identical in Colab and the backend), accelerate ≥ 0.26, seqeval 1.2 |

### 6.2 Training data and preprocessing

| Item | Value |
|---|---|
| Training set | IndicPromptLeak **train**: 2,000 prompts (1,000 EN / 1,000 HI); NER spans: PERSON 946, ORG 416, LOCATION 378 |
| Validation set | IndicPromptLeak **val**: 300 prompts (150 EN / 150 HI); PERSON 138, ORG 59, LOCATION 54 |
| Test set | never used in training or calibration (used only by the evaluation harness) |
| Word splitting | one regex `WORD_RE` (runs of non-space, non-ASCII-punctuation characters, or a single punctuation mark), **identical** in the notebook and in `backend/app/detection/ner_muril.py` |
| Label scheme | character spans → word-level BIO tags |
| Sub-word alignment | first WordPiece of each word gets the word's label; later pieces and [CLS]/[SEP] get −100 (ignored in the loss); inference also reads only the first piece |
| Casing | `do_lower_case=False` (cased model: capital letters are a useful hint for names) |
| Max sequence length | 256 tokens (inference uses overlapping windows, stride 32, batch 8) |

### 6.3 Hyperparameters

| Hyperparameter | Value |
|---|---|
| Optimiser | AdamW (Hugging Face Trainer default) |
| Learning rate | 3e-5, linear schedule, warm-up ratio 0.1 |
| Batch size | 16 (train), 32 (eval) |
| Epochs | up to 5, **early stopping** with patience 2 on val seqeval F1; best epoch restored (`load_best_model_at_end`) |
| Weight decay | 0.01 |
| Precision | fp16 mixed precision on the T4 GPU |
| Seed | 42 (`set_seed`, Trainer seed) |
| Checkpoints | saved every epoch, `save_total_limit = 2` |
| Hardware | Google Colab free tier, NVIDIA Tesla T4 (16 GB); ~1–3 min per epoch, ~15–25 min for the whole notebook |
| MuRIL-specific fix | the final LayerNorm of `muril-base-cased` has tiny weights (mean ≈ 0.015 vs ≈ 0.45 in other layers), so the classifier receives vectors ~40× smaller than in a normal BERT and learns nothing (all-`O` predictions, F1 = 0). The notebook rescales that LayerNorm's weight and bias to the average magnitude of the other layers before training (information-preserving; saved with the model) |

### 6.4 Validation scores (seqeval, entity-level exact match)

| Metric | Value |
|---|---|
| Val F1 (all) | **0.998** |
| Val F1 English | **1.000** |
| Val F1 Hinglish | **0.996** |

The very high val score reflects that val and train share template families (see section 11); the honest comparison is
the **test-split** evaluation against spaCy in section 2.

### 6.5 Confidence calibration (temperature scaling)

PromptGate's confidence gate (redact ≥ 0.85, LDP 0.40–0.85, keep < 0.40) needs calibrated confidences, so one
temperature T is fitted on val by minimising NLL (L-BFGS on log T, lr 0.05, 200 iterations).
Confidence = softmax(logits / T), averaged over the entity's words.

| Metric | Before | After |
|---|---|---|
| Temperature T | 1.000 | **0.683** |
| ECE (all words, 15 bins) | 0.0015 | **0.0001** |
| Entity ECE (words that are or look like entities) | 0.0095 | **0.0017** |
| NLL | 0.0019 | **0.0007** |

T < 1 means the fine-tuned model was slightly **under**-confident on this data; scaling sharpens it. Trained
2026-12-09 23:02 UTC. (The notebook was run without saving per-epoch outputs, so per-epoch loss curves are not
recorded; re-run the notebook to capture them for the report.)

### 6.6 spaCy fallback NER
`en_core_web_sm` (spaCy 3.8) is used when the MuRIL folder is missing. It has no probabilities, so fixed priors are used:
PERSON 0.80, ORG 0.70, GPE→LOCATION 0.80, LOC→LOCATION 0.75, FAC→LOCATION 0.65.

---

## 7. System parameters

### 7.1 Detection confidence rules

| Rule | Value |
|---|---|
| Rule match that passes validation | **0.97** |
| Correct format but fails validation (e.g. 12 digits failing Verhoeff) | **0.55** (kept, not dropped) |
| Context word within 5 words before/after (160-char window) | **+0.10** |
| Penalty word nearby (example(s), sample(s), dummy, test, xxxx, udaharan, namuna) | **−0.30** |
| Words that must **not** change confidence | "demo", "fake", bare "mera" (regression-tested) |
| Gazetteer-only match (names/places) | **0.60** |
| Model + gazetteer agree on a span | +0.10 (spaCy) / +0.05 (calibrated MuRIL), capped at 0.95 |
| Final clamp | [0, 1] |
| Generic `key=value` secret | Shannon entropy ≥ **3.5** bits/char |
| Known-prefix API key body | entropy ≥ 2.5 (below = placeholder like `sk-xxxx`) |

Boost terms include: aadhaar/aadhar/adhaar/adhar/uid, pan/pan card/pan number, gst/gstin, upi/vpa, ifsc, bank
account/account number, vehicle/gaadi/number plate/rc, password/passwd/pwd/passcode, api key/access key/secret
key/token/secret/bearer/credentials, phone/mobile/contact/whatsapp/email/ip address, mera number/mera phone/mera email.

### 7.2 Validators

| Entity | Pattern and validation |
|---|---|
| AADHAAR | 12 digits (4-4-4, spaces/hyphens optional), first digit 2–9, **Verhoeff checksum** |
| PAN | `[A-Z]{5}[0-9]{4}[A-Z]`, 4th letter ∈ {P,C,H,F,A,T,B,L,J,G} (holder type) |
| GSTIN | 2-digit state code + PAN + 1 entity char + `Z` + **official GSTIN check character** (mod-36) |
| UPI_ID | `handle@psp`, PSP ∈ {okaxis, oksbi, okhdfcbank, okicici, ybl, ibl, axl, paytm, upi, apl} |
| IFSC | `[A-Z]{4}0[A-Z0-9]{6}` |
| PHONE_IN | optional +91 / 91 / 0, then 10 digits starting 6–9; spaces/hyphens allowed |
| VEHICLE_IN | valid state/UT code + 1–2 digits + 1–3 letters + 4 digits |
| API_KEY | prefixes `sk-`, `sk-ant-`, `AKIA`, `AIza`, `ghp_`, `gho_`, `xoxb-`/`xoxp-`, Bearer tokens; generic high-entropy `key=value` |
| PASSWORD | `password/passwd/pwd/pass` + `:`/`=`, plus natural English/Hinglish phrasings ("my password is X", "mera password X hai") |
| EMAIL, IP_ADDRESS | standard e-mail; IPv4 with octet range check; IPv6 |

### 7.3 Risk scoring

| Item | Value |
|---|---|
| Formula | risk = 1 − Π (1 − wᵢ · cᵢ) over all detected spans (w = severity weight, c = confidence) |
| Severity weights | LOW 0.20 · MEDIUM 0.50 · HIGH 0.80 · CRITICAL 1.00 |
| Bands | < 0.50 LOW · < 0.75 MEDIUM · < 0.90 HIGH · otherwise CRITICAL |

### 7.4 Default policy (`backend/policies.yaml`)

| Entity | Severity | Action | ε |
|---|---|---|---|
| AADHAAR | CRITICAL | BLOCK (when confidence ≥ 0.85, else SANITIZE) | 1.0 |
| API_KEY | CRITICAL | BLOCK | 1.0 |
| PASSWORD | HIGH | PRIVATE_ROUTE | 1.0 |
| PAN | HIGH | SANITIZE | 1.0 |
| GSTIN, UPI_ID, PHONE_IN, EMAIL, IP_ADDRESS, PERSON | MEDIUM | SANITIZE | 1.0 |
| ORG, IFSC, VEHICLE_IN | LOW | SANITIZE | 1.0 |
| LOCATION | LOW | ALLOW | 1.0 |

Strongest action wins: BLOCK > PRIVATE_ROUTE > SANITIZE > ALLOW. Global: τ_high = 0.85, τ_low = 0.40, demo_seed = null.

### 7.5 Protection: confidence gate and selective LDP

| Confidence | Treatment |
|---|---|
| API_KEY / PASSWORD (any confidence) | typed redaction, **never** LDP |
| ≥ τ_high (0.85) | typed redaction: `[PAN_1]`, `[PERSON_2]` … (same value → same placeholder in a request) |
| τ_low (0.40) ≤ c < τ_high | character-level LDP on that span only (k-ary randomized response) |
| < τ_low | kept unchanged |

k-ary randomized response: keep each character with p = e^ε / (e^ε + k − 1), otherwise replace it with a uniformly
random *different* character of the span's alphabet (digits k = 10, letters k = 26 with case kept, alphanumeric k = 62).
Spaces and punctuation are kept. RNG: `secrets.SystemRandom` (or `random.Random(demo_seed)` for repeatable demos).
When perturbed text is sent, a system note is added: *"Some words contain deliberate character noise; read them from
context."* Placeholders are restored in the reply; perturbed spans are not.

Keep probability p per character:

| ε | digits (k = 10) | letters (k = 26) | alphanumeric (k = 62) |
|---|---|---|---|
| 1 (default) | 0.232 | 0.098 | 0.043 |
| 2 | 0.451 | 0.228 | 0.108 |
| 4 | 0.858 | 0.686 | 0.472 |
| 6 | 0.978 | 0.942 | 0.869 |
| 8 | 0.997 | 0.992 | 0.980 |
| 10 | 1.000 | 0.999 | 0.997 |

### 7.6 Routing

| Action | Route | Fallback |
|---|---|---|
| ALLOW / SANITIZE | Gemini `gemini-flash-lite-latest` via LiteLLM (timeout 20 s, no retries) | built-in mock reply (`mock-cloud`) |
| PRIVATE_ROUTE | local Ollama `qwen2.5:3b` at `127.0.0.1:11434` (0.8 s reachability probe, cached 10 s; timeout 45 s; max 220 new tokens; `keep_alive` 30 min) | built-in local reply (`mock-local`); nothing leaves the machine |
| BLOCK | nothing is sent; reasons returned | — |
| `PROMPTGATE_DEMO_MODE=true` | mock everywhere (offline demo) | — |

Every reply reports the route and model actually used (`gemini` / `ollama` / `mock`) and the fallback reason.

### 7.7 Audit log (privacy by design)
SQLite (`backend/promptgate.db`). Stored per request: id, timestamp, risk score/level, action, entity counts by type,
treatment counts, ε used, route, model, prompt length, latency, source (scan/chat), is_demo.
**Never stored:** prompt text, detected values, replies.

### 7.8 Input limits
20,000 characters per text; 60,000 characters per chat request in total (all history is re-scanned and protected).

---

## 8. Evaluation methodology

| Item | Definition |
|---|---|
| Span matching | one-to-one, same type. **Exact**: identical start, end and type. **Partial**: same type and ≥ 1 overlapping character (largest overlaps paired first) |
| Precision / Recall / F1 | micro-averaged over spans; also per entity type and per language |
| Leak rate | share of gold sensitive spans whose exact value still appears in the text that system would send to the cloud. BLOCK and PRIVATE_ROUTE send nothing to the cloud; LOCATION is ALLOWed by the default policy, so it counts as leaked for PromptGate |
| Prompt leak rate | share of prompts with ≥ 1 leaked span |
| FPR (negatives) | share of the 100 negative prompts with ≥ 1 flagged span |
| Latency | wall-clock per prompt in the harness process, median and p95 (ms), CPU |
| Systems compared | PromptGate full (spaCy NER and MuRIL NER variants), Microsoft Presidio (default), Presidio + Indian regex (no validation), LLM Guard (Anonymize scanner) |
| Ablations | regex only (no validation); regex + validation; NER only (spaCy / MuRIL + gazetteer); regex + validation + spaCy only; uncertain band redacted / unchanged instead of LDP |
| LDP experiment | uncertain-band prompts (≤ 30 % negatives), reconstruction prompt to Gemini and Ollama, ε sweep, BERTScore (`distilbert-base-uncased`) + token F1; all LLM replies cached in `eval/cache/` |
| Seeds | dataset 42 · quick-run sample 11 · LDP subset 7 · MuRIL training 42 |

---

## 9. Tech stack

### 9.1 Backend (Python 3.11)

| Technology (version) | What it does in PromptGate | Why it was chosen |
|---|---|---|
| **Python 3.11** | language for the whole backend, dataset and evaluation | the ML ecosystem (spaCy, transformers, Presidio) is Python-first; 3.11 is fast and supported by every library we need (3.12+ still breaks some NLP wheels on Windows) |
| **FastAPI** (0.166) | the REST API (`/v1/scan`, `/v1/chat`, `/v1/audit`, `/v1/stats`, `/v1/policy`, `/v1/results`, `/health`) and the lifespan hook that loads the models once and runs a warm-up scan | automatic request/response validation from type hints, automatic OpenAPI docs at `/docs` (useful for the demo and the report), async-capable and one of the fastest Python frameworks |
| **Uvicorn** (0.56) | ASGI server that runs the FastAPI app | the standard, lightweight production server for FastAPI; works on Windows |
| **Pydantic v2** (2.14) | request/response schemas, policy validation before saving `policies.yaml`, input limits | Rust-backed validation (fast); invalid policies are rejected with clear 422 errors instead of crashing |
| **PyYAML** (6.0) | reads/writes the human-editable policy file | YAML is readable by security teams who are not programmers; comments and alignment are preserved on save |
| **python-dotenv** | loads `backend/.env` (Gemini key, model names, demo mode) | keeps secrets out of the code and out of git |
| **Regex + hand-written validators** (Verhoeff, GSTIN mod-36, PAN holder type, state codes) | detects the 11 rule-based entity types | deterministic, explainable, ~0.5 ms per prompt; the validators are what turn look-alikes (order numbers) into low-confidence spans instead of false alarms |
| **spaCy** (3.8, `en_core_web_sm`) | fallback NER for PERSON/ORG/LOCATION | small (12 MB), CPU-fast, no GPU needed; guarantees the system works even without the fine-tuned model |
| **PyTorch** (2.15, CPU) + **Hugging Face transformers** (4.51.3) | runs the fine-tuned MuRIL token-classification model on CPU | the standard stack for BERT models; the exact transformers version is pinned in both Colab and the backend so the saved model loads identically |
| **MuRIL** (`google/muril-base-cased`) | base model fine-tuned for Hinglish names | pre-trained by Google on Indian languages **and their romanised (transliterated) forms**, exactly the Hinglish we need; mBERT/XLM-R see little romanised Hindi |
| **Indian gazetteer** (647 first names, 278 surnames, 142 places) + stoplists | boosts/finds Indian names and places, removes tech words ("Python", "React") and Hinglish function words from NER spans | cheap recall boost for Indian names that small English models miss; agreement with the model raises confidence |
| **LiteLLM** (1.113) | calls Gemini (cloud route) | one OpenAI-style interface for 100+ providers, so swapping Gemini for another model is a config change; supports timeouts and retries |
| **Google Gemini** (`gemini-flash-lite-latest`) | the cloud LLM for ALLOW/SANITIZE prompts and the LDP reconstruction attacker | free tier (no paid services allowed); Flash-Lite answers in ~1–3 s and rarely times out during a live demo |
| **httpx** (0.29) | calls Ollama's local HTTP API and the reachability probe | modern HTTP client with strict timeouts |
| **Ollama** + **Qwen2.5 3B** | the local LLM for PRIVATE_ROUTE prompts (passwords never leave the laptop) | free, one-command install on Windows, runs a 3B model on a laptop CPU (~12–25 s per answer); Qwen2.5 3B is one of the strongest small multilingual models |
| **SQLite** (Python stdlib) | metadata-only audit log and dashboard statistics | zero setup, a single file, no server; enough for one gateway instance |
| **pytest** (9.2) | 241 backend + 56 dataset/eval tests | the standard Python test runner; fixtures give each test an isolated app, DB and policy |

### 9.2 Frontend (TypeScript)

| Technology (version) | What it does | Why it was chosen |
|---|---|---|
| **React 19** | the single-page UI (Home, Playground, Chat, Audit, Policy, Results) | the most widely used UI library; component model fits the many small views (highlights, badges, charts) |
| **TypeScript** (7.0) | typed client and components; API types mirror the Pydantic schemas | catches API-shape mismatches at build time instead of during the demo |
| **Vite** (8.4) | dev server with hot reload and the production build | near-instant start and reload; far simpler than webpack |
| **Tailwind CSS v4** | styling with design tokens (colours, spacing, dark theme) | consistent spacing/colours without writing CSS files; tokens defined once in `index.css` |
| **shadcn/ui** + **Radix UI** | accessible building blocks (buttons, tabs, hover cards, tables) | copy-in components we own and can restyle; Radix handles keyboard and screen-reader accessibility |
| **Framer Motion** (15) | small animations (page transitions, result reveal, placeholder chips) | declarative animations that respect "reduce motion" |
| **Recharts** (3.11) | Audit charts (actions over 7 days, entity types, risk levels) and Results charts | React-native charting with good defaults; animations disabled so auto-refresh does not flicker |
| **Lucide** icons, **Sonner** toasts, **Geist / JetBrains Mono** fonts | icons, notifications, typography | lightweight, consistent, open-source |
| **oxlint** | linting | very fast Rust-based linter; zero-config for React/TS |

### 9.3 Machine learning, dataset and evaluation

| Technology | What it does | Why it was chosen |
|---|---|---|
| **Google Colab** (free T4 GPU) | fine-tunes MuRIL (~15–25 min) | free GPU; training a 237 M-parameter BERT on a laptop CPU would take hours |
| **Hugging Face Trainer** + **accelerate** | training loop, evaluation per epoch, early stopping, fp16 | reliable, well-documented, few lines of code |
| **seqeval** (1.2) | entity-level NER P/R/F1 (BIO) | the standard NER scorer (CoNLL-style exact entity match) |
| **Faker** (`en_IN`, 37) | fake Indian names, companies, cities for IndicPromptLeak | locale-specific fake data; no real personal data anywhere |
| **Microsoft Presidio** (2.2) | baseline PII detector | the most widely used open-source PII tool, the obvious industry baseline |
| **LLM Guard** (0.3.16) | baseline (Anonymize scanner) | a popular LLM-specific security toolkit; shows how LLM-focused tools do on Indian data |
| **BERTScore** (0.3.13, `distilbert-base-uncased`) | answer-quality metric in the LDP experiment | semantic similarity that tolerates paraphrases better than exact token overlap; DistilBERT keeps it CPU-friendly |

### 9.4 Tooling and operations

| Technology | What it does | Why |
|---|---|---|
| **PowerShell scripts** (`setup.ps1`, `start.ps1`, `install-muril.ps1`, `setup-eval.ps1`) | one-command setup and start on Windows, `-Demo` offline mode | the team and the demo laptop run Windows; idempotent setup avoids "works on my machine" |
| **Git + GitHub** | version control | standard; history documents each build step |
| **Headless Chrome** (CDP) | UI screenshots at 1366×768 and 375 px during verification | checks the real rendered UI, not just the build |

---

## 10. Software quality and testing

| Check | Result |
|---|---|
| Backend tests (`backend/tests`, pytest) | **241 passed** |
| Dataset + evaluation tests (repo root) | **56 passed** |
| End-to-end check (`tests/e2e_check.py`: every endpoint + every Playground example + UI routes) | **60–62 passed, 0 failed** (live with Gemini + Ollama; demo mode; isolated `--spawn`) |
| Frontend | `npm run build` (type-check + production build) and `oxlint`: clean |
| Privacy regression tests | audit rows contain no prompt text/values; the exact payload sent to the LLM contains no redacted value, including on follow-up turns whose history holds the restored reply |
| Robustness | API never crashes: missing spaCy/MuRIL/Gemini/Ollama degrade gracefully and are reported in `/health`; unexpected errors return JSON 500; locked policy file returns 503 |

---

## 11. Limitations and threats to validity

- **Same authors for templates, gazetteer and detectors.** The test split uses fresh fake values but the same template
  families as train, so scores are optimistic compared with real user prompts (this also explains MuRIL's 0.998 val F1).
- **Test split not hand-verified yet**; all numbers are preliminary until `test.verified.jsonl` exists.
- **LDP experiment is small** (quick run: n = 8 sensitive and 22 false-positive spans). Run the full sweep before citing it.
- **Synthetic data only**; no real-world prompt logs (by design, for privacy).
- **CPU latency** depends on the laptop; MuRIL adds tens to hundreds of ms per prompt compared with spaCy (section 4).
- **Restore exposes values locally by design**: the reply shown to the user contains the real values again, but the
  model only ever saw placeholders (the UI marks restored values and can show the model's raw reply).

---

## 12. How to reproduce every number

```powershell
# dataset (seed 42) and its statistics -> dataset\*.jsonl, dataset\stats.json
backend\.venv\Scripts\python.exe dataset\generator.py

# detection results on the full test split, spaCy and MuRIL (no API calls)
backend\.venv\Scripts\python.exe eval\run_all.py --skip-ldp

# full evaluation incl. the LDP sweep (hours on the Gemini free tier; replies are cached and resumable)
backend\.venv\Scripts\python.exe eval\run_all.py

# MuRIL training: open notebooks\muril_ner_finetune.ipynb in Google Colab (T4 GPU), run all cells,
# then install the downloaded model:
powershell -ExecutionPolicy Bypass -File scripts\install-muril.ps1

# tests
cd backend; .\.venv\Scripts\python.exe -m pytest; cd ..
backend\.venv\Scripts\python.exe -m pytest
backend\.venv\Scripts\python.exe tests\e2e_check.py
```

Source files for the numbers above: `eval/results/*.json` and `eval/results/results.md` (evaluation),
`dataset/stats.json` (dataset), `backend/models/muril-ner/temperature.json` (training/calibration),
`notebooks/muril_ner_finetune.ipynb` (hyperparameters), `backend/policies.yaml` and `backend/app/` (parameters).
