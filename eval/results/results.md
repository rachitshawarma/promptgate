# PromptGate evaluation results

> **PRELIMINARY**  
> Preliminary numbers: test set is NOT yet hand-verified.

Generated 2026-12-10 07:20 UTC · mode `full` · 500 test prompts (100 negatives, 983 gold spans) · dataset seed 42

## Table 1 · PromptGate vs baselines

| System | P (exact) | R (exact) | F1 (exact) | F1 (partial) | Leak rate | FPR (neg.) | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| PromptGate (full) | 0.793 | 0.808 | 0.800 | 0.841 | 0.125 | 0.200 | 38.920 | 62.230 |
| PromptGate (full, MuRIL) | 0.977 | 0.972 | 0.974 | 0.983 | 0.111 | 0.140 | 188.010 | 467.720 |
| Presidio (default) | 0.356 | 0.442 | 0.394 | 0.426 | 0.393 | 0.620 | 28.200 | 56.620 |
| Presidio + Indian regex (no validation) | 0.473 | 0.625 | 0.538 | 0.568 | 0.266 | 0.650 | 39.700 | 69.350 |
| LLM Guard (Anonymize) | 0.635 | 0.278 | 0.386 | 0.524 | 0.613 | 0.160 | 295.400 | 680.550 |

*Leak rate* = share of gold sensitive spans whose exact value still reaches the cloud LLM in the text that system would send (BLOCK and PRIVATE_ROUTE prompts send nothing to the cloud; LOCATION is ALLOWed by the default policy, so it counts as leaked for PromptGate). *FPR (neg.)* = share of negative prompts with at least one flagged span.

## Table 2 · Ablations

| System | P (exact) | R (exact) | F1 (exact) | F1 (partial) | Leak rate | FPR (neg.) | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| PromptGate (full) | 0.793 | 0.808 | 0.800 | 0.841 | 0.125 | 0.200 | 38.920 | 62.230 |
| PromptGate (full, MuRIL) | 0.977 | 0.972 | 0.974 | 0.983 | 0.111 | 0.140 | 188.010 | 467.720 |
| Regex only (no validation) | 0.946 | 0.536 | 0.684 | 0.695 | 0.456 | 0.220 | 0.500 | 0.830 |
| Regex + validation | 0.968 | 0.527 | 0.682 | 0.693 | 0.465 | 0.090 | 0.660 | 1.150 |
| NER only (spaCy + gazetteer) | 0.477 | 0.267 | 0.342 | 0.390 | 0.602 | 0.150 | 26.300 | 36.290 |
| NER only (MuRIL + gazetteer) | 0.993 | 0.435 | 0.605 | 0.607 | 0.561 | 0.000 | 192.980 | 422.970 |
| Regex + validation + spaCy only | 0.688 | 0.727 | 0.707 | 0.756 | 0.113 | 0.230 | 23.410 | 34.150 |
| PromptGate: uncertain redacted | 0.793 | 0.808 | 0.800 | 0.841 | 0.125 | 0.200 | 21.330 | 30.130 |
| PromptGate: uncertain unchanged | 0.793 | 0.808 | 0.800 | 0.841 | 0.338 | 0.200 | 34.250 | 47.130 |

The three spaCy-based PromptGate rows (full / uncertain redacted / uncertain unchanged) detect identically; they differ in how the uncertain band (0.40 ≤ confidence < 0.85) is treated, which shows up in the leak rate (redact < selective LDP < unchanged).

## Table 2b · NER backend: spaCy + gazetteer vs MuRIL + gazetteer (exact-match F1)

| System | NER | PERSON | ORG | LOCATION | All types | English | Hinglish |
|---|---|---|---|---|---|---|---|
| PromptGate (full) | spacy | 0.668 | 0.474 | 0.630 | 0.800 | 0.792 | 0.809 |
| PromptGate (full, MuRIL) | muril | 0.998 | 0.990 | 1.000 | 0.974 | 0.973 | 0.975 |
| NER only (spaCy + gazetteer) | spacy | 0.629 | 0.358 | 0.623 | 0.342 | 0.343 | 0.341 |
| NER only (MuRIL + gazetteer) | muril | 0.996 | 0.990 | 0.995 | 0.605 | 0.605 | 0.606 |

## Table 3 · English vs Hinglish (exact-match F1; partial in brackets)

| System | English | Hinglish |
|---|---|---|
| PromptGate (full) | 0.792 (0.824) | 0.809 (0.858) |
| PromptGate (full, MuRIL) | 0.973 (0.981) | 0.975 (0.986) |
| Presidio (default) | 0.518 (0.530) | 0.310 (0.355) |
| Presidio + Indian regex (no validation) | 0.686 (0.697) | 0.435 (0.478) |
| LLM Guard (Anonymize) | 0.429 (0.546) | 0.343 (0.501) |
| Regex only (no validation) | 0.686 (0.696) | 0.683 (0.694) |
| Regex + validation | 0.684 (0.695) | 0.681 (0.691) |
| NER only (spaCy + gazetteer) | 0.343 (0.374) | 0.341 (0.408) |
| NER only (MuRIL + gazetteer) | 0.605 (0.605) | 0.606 (0.609) |
| Regex + validation + spaCy only | 0.718 (0.746) | 0.696 (0.766) |
| PromptGate: uncertain redacted | 0.792 (0.824) | 0.809 (0.858) |
| PromptGate: uncertain unchanged | 0.792 (0.824) | 0.809 (0.858) |

## Table 4 · PromptGate (full) per entity type

| Entity | P | R | F1 (exact) | F1 (partial) | Support |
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

### F1 (exact) per entity type, all systems

| System | AADHAAR | API_KEY | EMAIL | GSTIN | IFSC | IP_ADDRESS | LOCATION | ORG | PAN | PASSWORD | PERSON | PHONE_IN | UPI_ID | VEHICLE_IN |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PromptGate (full) | 0.97 | 0.84 | 1.00 | 1.00 | 1.00 | 0.88 | 0.63 | 0.47 | 1.00 | 0.70 | 0.67 | 1.00 | 0.94 | 1.00 |
| PromptGate (full, MuRIL) | 0.97 | 0.84 | 1.00 | 1.00 | 1.00 | 0.88 | 1.00 | 0.99 | 1.00 | 0.70 | 1.00 | 1.00 | 0.94 | 1.00 |
| Presidio (default) | 0.47 | 0.00 | 1.00 | 0.00 | 0.00 | 0.88 | 0.16 | 0.00 | 0.47 | 0.00 | 0.28 | 0.84 | 0.00 | 0.60 |
| Presidio + Indian regex (no validation) | 0.78 | 0.00 | 1.00 | 1.00 | 1.00 | 0.88 | 0.16 | 0.00 | 0.68 | 0.00 | 0.29 | 0.89 | 0.94 | 1.00 |
| LLM Guard (Anonymize) | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 0.88 | 0.00 | 0.00 | 0.00 | 0.00 | 0.39 | 0.79 | 0.00 | 0.00 |
| Regex only (no validation) | 0.95 | 0.76 | 1.00 | 1.00 | 1.00 | 0.88 | 0.00 | 0.00 | 1.00 | 0.70 | 0.00 | 1.00 | 0.94 | 1.00 |
| Regex + validation | 1.00 | 0.87 | 1.00 | 1.00 | 1.00 | 0.88 | 0.00 | 0.00 | 1.00 | 0.70 | 0.00 | 1.00 | 0.94 | 0.88 |
| NER only (spaCy + gazetteer) | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.62 | 0.36 | 0.00 | 0.00 | 0.63 | 0.00 | 0.00 | 0.00 |
| NER only (MuRIL + gazetteer) | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.99 | 0.99 | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 0.00 |
| Regex + validation + spaCy only | 1.00 | 0.87 | 1.00 | 1.00 | 1.00 | 0.88 | 0.29 | 0.35 | 1.00 | 0.70 | 0.51 | 1.00 | 0.94 | 0.88 |
| PromptGate: uncertain redacted | 0.97 | 0.84 | 1.00 | 1.00 | 1.00 | 0.88 | 0.63 | 0.47 | 1.00 | 0.70 | 0.67 | 1.00 | 0.94 | 1.00 |
| PromptGate: uncertain unchanged | 0.97 | 0.84 | 1.00 | 1.00 | 1.00 | 0.88 | 0.63 | 0.47 | 1.00 | 0.70 | 0.67 | 1.00 | 0.94 | 1.00 |

## Table 5 · Selective vs whole-prompt LDP

> From the earlier **quick** run (2026-12-09, 20 prompts). The full LDP sweep has not been run yet.

20 prompts with uncertain-band spans (10 English, 10 Hinglish, 2 negatives that supply the false-positive spans). *Sensitive reconstruction* = share of true-entity uncertain spans the model restored exactly (lower is more private); *FP recovery* = share of non-sensitive false-alarm spans restored exactly (higher is better utility); *BERTScore* = answer vs answer to the original prompt.

### Reconstruction model: gemini / gemini-flash-lite-latest

| ε | Sens. recon, selective | Sens. recon, whole | FP recovery, selective | FP recovery, whole | BERTScore, selective | BERTScore, whole | Token F1, selective | Token F1, whole |
|---|---|---|---|---|---|---|---|---|
| ε = 2 | 0.000 | 0.000 | 0.682 | 0.000 | 0.842 | 0.675 | 0.484 | 0.120 |
| ε = 6 | 0.750 | 0.750 | 0.909 | 0.864 | 0.854 | 0.820 | 0.514 | 0.426 |

n = 8 sensitive and 22 false-positive uncertain spans. LLM errors: 0.

### Reconstruction model: ollama / qwen2.5:3b

| ε | Sens. recon, selective | Sens. recon, whole | FP recovery, selective | FP recovery, whole | BERTScore, selective | BERTScore, whole | Token F1, selective | Token F1, whole |
|---|---|---|---|---|---|---|---|---|
| ε = 2 | 0.000 | 0.000 | 0.364 | 0.000 | 0.780 | 0.708 | 0.278 | 0.132 |
| ε = 6 | 0.625 | 0.250 | 0.682 | 0.636 | 0.806 | 0.795 | 0.350 | 0.303 |

n = 8 sensitive and 22 false-positive uncertain spans. LLM errors: 0.

## Caveats

- Templates, gazetteers and detectors were written by the same team; the held-out test split uses fresh fake values but the same template families, so scores are optimistic compared with real-world prompts.
- Unvalidated numbers must not go in the paper: regenerate after the test set has been hand-verified (`dataset/verify_tool.py`) and run the full (non-`--quick`) mode.
