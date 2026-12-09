# Evaluation harness

```powershell
# one time: installs presidio, seqeval, bert-score, faker (+ tries llm-guard) into backend\.venv
powershell -ExecutionPolicy Bypass -File scripts\setup-eval.ps1

backend\.venv\Scripts\python.exe eval\run_all.py --quick     # 50 prompts, 2 epsilons, 20-prompt LDP subset
backend\.venv\Scripts\python.exe eval\run_all.py             # full: 500 prompts, 5 epsilons, 200-prompt LDP subset
backend\.venv\Scripts\python.exe eval\ldp_experiment.py --limit 20 --no-ollama   # LDP part only
backend\.venv\Scripts\python.exe eval\run_all.py --quick --ner-backend muril   # only MuRIL-based PromptGate rows (+ baselines)
```

Outputs go to `eval/results/` and are shown on the **Results** page: `baselines.json`, `ablation.json`, `language.json`,
`per_type.json`, `ldp_gemini.json` (+ `ldp_ollama.json` when a local model is reachable), `run_info.json`, `results.md`
(tables for the paper) and `detail/all_systems.json` (everything, per system).

| file | role |
|---|---|
| `systems.py` | one adapter interface: PromptGate full, Presidio default, Presidio + Indian regex (no validation), LLM Guard, and the ablations |
| `metrics.py` | P/R/F1 per type and overall (exact and partial overlap), English vs Hinglish, leak rate, false-positive rate on negatives, median / p95 latency |
| `ldp_experiment.py` | selective vs whole-prompt LDP: can an LLM reconstruct the noisy prompt? |
| `llm.py` | Gemini (LiteLLM) and Ollama clients with an on-disk cache in `eval/cache/` and retry/back-off |
| `run_all.py` | runs everything and writes the result files |

Notes
- The first LDP run calls Gemini about 4.5 s apart (free-tier limit), so the full sweep (about 2200 calls) takes hours. Every
  reply is cached, so an interrupted run resumes where it stopped and reruns are free. `--limit N` runs a smaller subset.
- Default reconstruction model is `gemini-flash-lite-latest` (`EVAL_GEMINI_MODEL` / `--gemini-model` to change it).
  If Ollama is reachable with `OLLAMA_MODEL` the same sweep also runs through it; `--no-ollama` skips that.
- BERTScore uses `distilbert-base-uncased` (small download). If it cannot load, token F1 is reported instead.
- **NER backend** (`--ner-backend both|spacy|muril`, default `both`): every PromptGate system records which NER it uses
  (`SystemInfo.ner_backend`). `pg_full` / `abl_ner_only` use spaCy + gazetteer; `pg_full_muril` / `abl_ner_only_muril` use the
  fine-tuned MuRIL + gazetteer from `backend/models/muril-ner` and are listed under *Skipped* when that folder is missing.
  With both present, `results.md` adds **Table 2b** (PERSON/ORG/LOCATION and English vs Hinglish F1, spaCy vs MuRIL).
- Tests: `backend\.venv\Scripts\python.exe -m pytest` from the repo root.
