# PromptGate evaluation results

> **PRELIMINARY**  
> Preliminary numbers: quick run on a sample of the test split; test set is NOT yet hand-verified.

Generated 2026-12-09 20:08 UTC · mode `quick` · 50 test prompts (10 negatives, 97 gold spans) · dataset seed 42

## Table 1 · PromptGate vs baselines

| System | P (exact) | R (exact) | F1 (exact) | F1 (partial) | Leak rate | FPR (neg.) | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| PromptGate (full) | 0.765 | 0.804 | 0.784 | 0.844 | 0.072 | 0.100 | 16.300 | 19.130 |
| Presidio (default) | 0.339 | 0.454 | 0.388 | 0.414 | 0.371 | 0.900 | 18.660 | 27.000 |
| Presidio + Indian regex (no validation) | 0.439 | 0.629 | 0.517 | 0.542 | 0.247 | 0.900 | 18.330 | 20.980 |
| LLM Guard (Anonymize) | 0.651 | 0.289 | 0.400 | 0.514 | 0.619 | 0.100 | 163.480 | 219.910 |

*Leak rate* = share of gold sensitive spans whose exact value still reaches the cloud LLM in the text that system would send (BLOCK and PRIVATE_ROUTE prompts send nothing to the cloud; LOCATION is ALLOWed by the default policy, so it counts as leaked for PromptGate). *FPR (neg.)* = share of negative prompts with at least one flagged span.

## Table 2 · Ablations

| System | P (exact) | R (exact) | F1 (exact) | F1 (partial) | Leak rate | FPR (neg.) | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| PromptGate (full) | 0.765 | 0.804 | 0.784 | 0.844 | 0.072 | 0.100 | 16.300 | 19.130 |
| Regex only (no validation) | 0.932 | 0.567 | 0.705 | 0.731 | 0.412 | 0.200 | 0.450 | 0.690 |
| Regex + validation | 0.965 | 0.567 | 0.714 | 0.740 | 0.412 | 0.000 | 0.570 | 0.780 |
| NER only (spaCy + gazetteer) | 0.511 | 0.237 | 0.324 | 0.380 | 0.639 | 0.100 | 18.790 | 21.990 |
| Regex + validation + spaCy only | 0.748 | 0.763 | 0.755 | 0.816 | 0.083 | 0.100 | 15.850 | 18.520 |
| PromptGate: uncertain redacted | 0.765 | 0.804 | 0.784 | 0.844 | 0.072 | 0.100 | 15.950 | 18.510 |
| PromptGate: uncertain unchanged | 0.765 | 0.804 | 0.784 | 0.844 | 0.299 | 0.100 | 16.350 | 20.120 |

The three PromptGate rows detect identically; they differ in how the uncertain band (0.40 ≤ confidence < 0.85) is treated, which shows up in the leak rate (redact < selective LDP < unchanged).

## Table 3 · English vs Hinglish (exact-match F1; partial in brackets)

| System | English | Hinglish |
|---|---|---|
| PromptGate (full) | 0.829 (0.829) | 0.752 (0.855) |
| Presidio (default) | 0.500 (0.500) | 0.331 (0.371) |
| Presidio + Indian regex (no validation) | 0.718 (0.718) | 0.418 (0.456) |
| LLM Guard (Anonymize) | 0.414 (0.517) | 0.390 (0.512) |
| Regex only (no validation) | 0.750 (0.750) | 0.674 (0.717) |
| Regex + validation | 0.762 (0.762) | 0.681 (0.725) |
| NER only (spaCy + gazetteer) | 0.345 (0.345) | 0.309 (0.405) |
| Regex + validation + spaCy only | 0.815 (0.815) | 0.713 (0.817) |
| PromptGate: uncertain redacted | 0.829 (0.829) | 0.752 (0.855) |
| PromptGate: uncertain unchanged | 0.829 (0.829) | 0.752 (0.855) |

## Table 4 · PromptGate (full) per entity type

| Entity | P | R | F1 (exact) | F1 (partial) | Support |
|---|---|---|---|---|---|
| AADHAAR | 1.000 | 1.000 | 1.000 | 1.000 | 3 |
| API_KEY | 1.000 | 1.000 | 1.000 | 1.000 | 4 |
| EMAIL | 1.000 | 1.000 | 1.000 | 1.000 | 12 |
| GSTIN | 1.000 | 1.000 | 1.000 | 1.000 | 5 |
| IFSC | 1.000 | 1.000 | 1.000 | 1.000 | 4 |
| IP_ADDRESS | 1.000 | 1.000 | 1.000 | 1.000 | 2 |
| LOCATION | 0.500 | 0.286 | 0.364 | 0.364 | 7 |
| ORG | 0.389 | 0.636 | 0.483 | 0.552 | 11 |
| PAN | 1.000 | 1.000 | 1.000 | 1.000 | 7 |
| PASSWORD | 0.500 | 0.400 | 0.444 | 0.889 | 5 |
| PERSON | 0.609 | 0.667 | 0.636 | 0.773 | 21 |
| PHONE_IN | 1.000 | 1.000 | 1.000 | 1.000 | 9 |
| UPI_ID | 1.000 | 1.000 | 1.000 | 1.000 | 4 |
| VEHICLE_IN | 1.000 | 1.000 | 1.000 | 1.000 | 3 |

### F1 (exact) per entity type, all systems

| System | AADHAAR | API_KEY | EMAIL | GSTIN | IFSC | IP_ADDRESS | LOCATION | ORG | PAN | PASSWORD | PERSON | PHONE_IN | UPI_ID | VEHICLE_IN |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PromptGate (full) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.36 | 0.48 | 1.00 | 0.44 | 0.64 | 1.00 | 1.00 | 1.00 |
| Presidio (default) | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 1.00 | 0.10 | 0.00 | 0.50 | 0.00 | 0.26 | 0.75 | 0.00 | 0.80 |
| Presidio + Indian regex (no validation) | 0.55 | 0.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.10 | 0.00 | 0.67 | 0.00 | 0.28 | 0.78 | 1.00 | 1.00 |
| LLM Guard (Anonymize) | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.37 | 0.75 | 0.00 | 0.00 |
| Regex only (no validation) | 1.00 | 0.80 | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.00 | 1.00 | 0.44 | 0.00 | 1.00 | 1.00 | 1.00 |
| Regex + validation | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.00 | 1.00 | 0.44 | 0.00 | 1.00 | 1.00 | 1.00 |
| NER only (spaCy + gazetteer) | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.36 | 0.48 | 0.00 | 0.00 | 0.64 | 0.00 | 0.00 | 0.00 |
| Regex + validation + spaCy only | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.20 | 0.47 | 1.00 | 0.44 | 0.54 | 1.00 | 1.00 | 1.00 |
| PromptGate: uncertain redacted | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.36 | 0.48 | 1.00 | 0.44 | 0.64 | 1.00 | 1.00 | 1.00 |
| PromptGate: uncertain unchanged | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.36 | 0.48 | 1.00 | 0.44 | 0.64 | 1.00 | 1.00 | 1.00 |

## Table 5 · Selective vs whole-prompt LDP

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
