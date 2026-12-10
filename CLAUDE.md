# PromptGate — project guide for Claude

College project (VIT Pune, CSE-AI, team of 4). The user is a beginner on **Windows**: set things up so they just work, and explain any command the user has to run themselves.

## Working rules for every session
- **Commit with git yourself at the end of every task**, with a clear message.
- **Do all testing and verification yourself** (pytest, start servers and hit endpoints, `npm run build`, dev-server checks). Never hand the user a "please run X to check" step. When a task is done, tell the user you are ready for the next prompt.
- Never ask the user to paste API keys or secrets into chat. Secrets go in `backend/.env`, which is gitignored. Open it for the user with `notepad backend\.env`.
- Always call the venv's Python directly as `backend\.venv\Scripts\python.exe`. Never rely on `Activate.ps1`, because PowerShell's execution policy often blocks it.
- npm quirk on this machine: the user's global npm config sets `allow-scripts`, which breaks `npx shadcn ...`. shadcn is installed locally, so run it as `frontend\node_modules\.bin\shadcn.cmd add <component>`.
- Do not implement features before they are asked for. Build one prompt or step at a time.

---

## Product
PromptGate is a privacy middleware that sits between users and cloud LLMs. Every prompt is scanned before it leaves the machine. PromptGate:
- detects Indian identifiers, technical secrets and names, including in Hinglish (romanised Hindi mixed with English)
- scores the risk
- applies a YAML policy (ALLOW / SANITIZE / PRIVATE_ROUTE / BLOCK)
- protects the prompt with typed redaction or confidence-gated selective LDP
- routes it to a cloud or local LLM
- restores placeholders in the reply
- logs metadata only

## Entity types (14)
**Indian identifiers** (regex plus validation):
- **AADHAAR**: 12 digits, optionally grouped 4-4-4 with spaces or hyphens. The first digit is 2-9 and the Verhoeff checksum must pass.
- **PAN**: `[A-Z]{5}[0-9]{4}[A-Z]`. The 4th letter is one of {P,C,H,F,A,T,B,L,J,G}.
- **GSTIN**: a 2-digit state code (01-38), then a PAN, then 1 alphanumeric character, then `Z`, then 1 check character. Validate it with the official GSTIN check-character algorithm.
- **UPI_ID**: `handle@psp`, where psp comes from a configurable list (okaxis, oksbi, okhdfcbank, okicici, ybl, ibl, axl, paytm, upi, apl).
- **IFSC**: `[A-Z]{4}0[A-Z0-9]{6}`.
- **PHONE_IN**: an optional +91 / 91 / 0, then 10 digits starting with 6-9. Spaces and hyphens are allowed.
- **VEHICLE_IN**: a state code (from a list of valid codes), then 1-2 digits, then 1-3 letters, then 4 digits. Spaces and hyphens are optional.

**Technical secrets:**
- **API_KEY**: known prefixes (`sk-`, `sk-ant-`, `AKIA`, `AIza`, `ghp_`, `gho_`, `xox[bp]-`, Bearer tokens), plus generic `key=value` pairs whose Shannon entropy is ≥ 3.5.
- **PASSWORD**: `password`/`passwd`/`pwd`/`pass` followed by `:` or `=`, AND natural phrasings in English and Hinglish ("my password is X", "mera password X hai", "pwd X").
- **EMAIL**, **IP_ADDRESS** (IPv4 with an octet range check, and IPv6).

**Named entities:** PERSON, ORG, LOCATION, behind the `NERBackend` interface (`app/detection/ner.py`), always combined with an Indian name/place gazetteer (`backend/data/gazetteer/`):
- **MuRIL + gazetteer** (`ner_muril.py`): `google/muril-base-cased` fine-tuned in Colab (`notebooks/muril_ner_finetune.ipynb`), temperature-calibrated, loaded once on CPU from `backend/models/muril-ner/` (gitignored; install with `scripts\install-muril.ps1`). Used automatically when that folder exists.
- **spaCy + gazetteer** (`en_core_web_sm`): the fallback when the folder is missing or fails to load. `PROMPTGATE_NER=auto|spacy|muril` overrides; `/health` reports the active backend under `ner.backend`.
- `merge.py`: the model and the gazetteer agreeing on a span raises confidence (+0.10 for spaCy, +0.05 for calibrated MuRIL, capped at 0.95).

## Confidence
- Every detection has a confidence between 0 and 1.
- A rule match that passes validation gets **0.97**.
- A value in the correct format that fails validation (e.g. 12 digits failing Verhoeff) gets **0.55**. It is kept, not dropped.
- Context words nearby (aadhaar, aadhar, pan card, upi, password, mera number, phone) add **+0.10**.
- Words like example, sample, dummy, test or xxxx subtract **0.30**. Only these (plus plurals/Hindi equivalents): "demo", "fake" or bare "mera" must never change confidence.
- Clamp the result to [0,1].
- NER confidence comes from the model (MuRIL: softmax(logits / T), averaged over the entity's words). Matches found only in the gazetteer get **0.60**.

## Risk
Severity weights: LOW 0.20, MEDIUM 0.50, HIGH 0.80, CRITICAL 1.00.

Default severities:

| Severity | Entity types |
|---|---|
| CRITICAL | AADHAAR, API_KEY |
| HIGH | PASSWORD, PAN |
| MEDIUM | GSTIN, UPI_ID, PHONE_IN, EMAIL, IP_ADDRESS, PERSON |
| LOW | ORG, IFSC, VEHICLE_IN, LOCATION |

`risk_score = 1 - Π(1 - weight_i * confidence_i)`

Bands: < 0.50 LOW, < 0.75 MEDIUM, < 0.90 HIGH, otherwise CRITICAL.

## Policy (`backend/policies.yaml`)
- Each entity type has a severity, an action and an epsilon.
- Default actions:
  - AADHAAR (when confidence ≥ 0.85): BLOCK
  - API_KEY: BLOCK
  - PASSWORD: PRIVATE_ROUTE
  - LOCATION: ALLOW
  - everything else: SANITIZE
- The strongest action wins: **BLOCK > PRIVATE_ROUTE > SANITIZE > ALLOW**.
- Global settings: `tau_high: 0.85`, `tau_low: 0.40`, `demo_seed: null`.

## Protection (only when the action is SANITIZE)
A confidence gate runs on each span:
- **API_KEY / PASSWORD**: never LDP. Always typed redaction.
- **confidence ≥ tau_high**: typed redaction with numbered placeholders such as `[PERSON_1]` or `[PAN_1]`. The same value gets the same placeholder within one request.
- **tau_low ≤ confidence < tau_high**: character-level LDP on that span only (k-ary randomized response).
  - Keep each character with probability p = e^ε / (e^ε + k − 1). Otherwise replace it with a uniformly random *different* character from the span's alphabet: digits k=10, letters k=26 (case kept), alphanumeric k=62.
  - Spaces and punctuation are kept.
  - Use `secrets.SystemRandom`. If `demo_seed` is set, use `random.Random(demo_seed)` so demos are repeatable.
- **confidence < tau_low**: leave the span unchanged.

Each span reports its treatment: `redacted` | `perturbed` | `kept`.

After the LLM replies, swap the placeholders back to their original values. Perturbed spans are not restored. When the text sent to the LLM contains perturbed spans, add a short system note: *some words contain deliberate character noise; read them from context.*

## Routing
- **ALLOW / SANITIZE** go to the cloud: Gemini via LiteLLM if `GEMINI_API_KEY` is set, otherwise a realistic mock reply.
- **PRIVATE_ROUTE** goes to local Ollama (`OLLAMA_MODEL`, default `qwen2.5:3b`) if it is reachable, otherwise a mock reply.
- **BLOCK**: nothing is sent. Return the reason.
- Every reply says which route and model was really used (`gemini` | `ollama` | `mock`).
- `PROMPTGATE_DEMO_MODE=true` forces the mock everywhere.

## API (FastAPI, JSON, CORS for http://localhost:5173)
- `GET /health` returns the status of the NER model, Gemini, Ollama (`active` = what the router really uses), demo mode, policy and `warmup_ms`.
- `POST /v1/scan {text}` returns `{original, protected_text, spans:[{start,end,type,text,confidence,severity,source,treatment}], risk_score, risk_level, action, reasons, latency_ms}`.
- `POST /v1/chat {messages:[...]}` returns the scan result plus `{sent_text, route, model, reply, restored_reply, fallback_reason, llm_latency_ms, system_note}`.
- `GET /v1/audit?limit=100`; `DELETE /v1/audit/demo` removes seeded demo rows only.
- `GET /v1/stats` returns counts by action, entity type and risk level, the average latency, and counts over time.
- `GET /v1/policy` and `PUT /v1/policy` (validated, then saved to `policies.yaml`).
- `GET /v1/results` reads `eval/results/*.json` if any exist.

## Audit (SQLite, `backend/promptgate.db`)
- Store: id, timestamp, risk_score, risk_level, action, entity counts by type, treatment counts, epsilon used, route, model, prompt_length, latency_ms, source (`scan`|`chat`), is_demo.
- Both `/v1/scan` and `/v1/chat` are logged. `scripts/seed_demo.py` writes `is_demo=1` rows.
- **NEVER store prompt text, detected values or replies.**

## Rules
- No paid services. Everything must run on a normal Windows laptop.
- The API must never crash. If spaCy, Gemini or Ollama is missing, degrade gracefully and report it in `/health`.
- Load models once at startup (FastAPI lifespan), never inside a request, then run one warm-up scan.
- Python 3.11, type hints everywhere, a pytest test for every module, small focused files.
- Never put real personal data anywhere. Tests and demos use generated fake values. Aadhaar, PAN and GSTIN values in tests must be generated so that their checksums are valid.
- Frontend: React + Vite + TypeScript + Tailwind CSS + shadcn/ui + Framer Motion + Recharts + Lucide icons, dark theme. The full UI is built later in its own step.

---

## Folder layout
```
promptgate/
├─ CLAUDE.md
├─ README.md               # overview, mermaid architecture, setup/start/tests
├─ DEMO.md                 # 5-minute demo script
├─ .env.example            # template; the real one is backend/.env (gitignored)
├─ backend/
│  ├─ app/
│  │  ├─ main.py           # FastAPI app, lifespan (loads NER once + warm-up scan), all routes
│  │  ├─ config.py         # env settings (GEMINI_API_KEY, GEMINI_MODEL, OLLAMA_MODEL, OLLAMA_URL, PROMPTGATE_DEMO_MODE, PROMPTGATE_NER, PROMPTGATE_DB)
│  │  ├─ schemas.py, pipeline.py   # request/response models; detect -> policy -> risk -> protect
│  │  ├─ detection/        # regex + validators, context words, NER (MuRIL/spaCy), gazetteer, stoplist, merge
│  │  ├─ risk.py           # risk scoring
│  │  ├─ policy.py         # policies.yaml load/validate/resolve/save (keeps the aligned layout)
│  │  ├─ protect/          # redaction + selective LDP + restore
│  │  ├─ router.py         # gemini / ollama (probe first) / mock; never raises
│  │  └─ audit.py          # SQLite metadata log (+ demo rows, daily stats)
│  ├─ tests/               # pytest
│  ├─ data/gazetteer/      # Indian name lists
│  ├─ models/muril-ner/    # fine-tuned MuRIL (gitignored; made by the Colab notebook)
│  ├─ policies.yaml
│  ├─ requirements.txt
│  └─ pytest.ini
├─ frontend/               # Vite + React + TS + Tailwind v4 + shadcn/ui (radix-nova, dark)
│  └─ src/  pages/ (Home, Playground, Chat, Audit, Policy, Results), components/{layout,scan,chat,audit,policy,results,common,ui},
│           lib/ (api.ts typed client via VITE_API_URL, types.ts, theme.ts colour tokens, segments.ts), hooks/; theme vars in index.css
├─ dataset/                # IndicPromptLeak: templates.yaml, generator.py, verify_tool.py, train/val/test.jsonl (fake data only)
├─ eval/                   # harness: systems.py, metrics.py, ldp_experiment.py, llm.py, run_all.py, requirements-eval.txt
│  ├─ results/             # evaluation JSON read by GET /v1/results (+ results.md for the paper)
│  └─ cache/               # LLM reply cache (gitignored)
├─ pytest.ini              # tests for dataset/ and eval/ (backend tests live in backend/tests)
├─ notebooks/             # muril_ner_finetune.ipynb (Google Colab, free T4 GPU)
└─ scripts/
   ├─ setup.ps1            # one-time setup (venv, pip, spaCy model, npm install)
   ├─ setup-eval.ps1       # optional: eval-only packages (presidio, bert-score, llm-guard ...)
   ├─ install-muril.ps1    # unzips Downloads\muril-ner.zip to backend\models\muril-ner and checks it loads
   ├─ start.ps1            # backend + frontend windows, waits for /health, status summary, browser; -Demo = offline
   └─ seed_demo.py         # ~200 demo audit rows over 7 days (--clear removes them)
tests/e2e_check.py         # end-to-end check of the running app (every endpoint + Playground example)
```

As modules grow, split them into packages (e.g. `app/detection/aadhaar.py`, `app/detection/verhoeff.py`) instead of writing long files.

## How to run (Windows, PowerShell, from the repo root)
```powershell
# one-time setup (fresh clone)
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

# add the Gemini key (optional; without it the cloud route uses the mock)
notepad backend\.env

# start everything (two windows + browser); -Demo = offline demo mode (mock replies)
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Demo

# demo audit data / end-to-end check (starts a temp demo backend if none is running)
backend\.venv\Scripts\python.exe scripts\seed_demo.py
backend\.venv\Scripts\python.exe tests\e2e_check.py

# backend tests
cd backend; .\.venv\Scripts\python.exe -m pytest

# dataset + evaluation tests (from the repo root)
backend\.venv\Scripts\python.exe -m pytest

# dataset and evaluation (see dataset\README.md and eval\README.md)
backend\.venv\Scripts\python.exe dataset\generator.py
backend\.venv\Scripts\python.exe eval\run_all.py --quick
backend\.venv\Scripts\python.exe eval\run_all.py --quick --ner-backend both   # spaCy vs MuRIL (both is the default)

# install the MuRIL model downloaded from Colab (Downloads\muril-ner.zip)
powershell -ExecutionPolicy Bypass -File scripts\install-muril.ps1

# frontend type-check + build
cd frontend; npm run build
```
- Backend: http://localhost:8000 (API docs at `/docs`)
- Frontend: http://localhost:5173
