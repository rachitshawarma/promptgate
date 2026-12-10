# PromptGate

**A privacy gateway between people and cloud LLMs, built for Indian data and Hinglish.**

Every prompt is scanned *on your machine* before anything is sent. PromptGate finds Indian identifiers
(Aadhaar, PAN, GSTIN, UPI, IFSC, phone, vehicle numbers), technical secrets (API keys, passwords, emails, IPs)
and names, including in Hinglish ("mera password X hai"). It then scores the risk and applies a YAML policy:

| Action | What happens |
|---|---|
| **ALLOW** | sent to the cloud model unchanged |
| **SANITIZE** | confident spans become typed placeholders (`[PAN_1]`), uncertain spans get character-level local differential privacy noise, and the placeholders are restored in the reply |
| **PRIVATE_ROUTE** | never leaves the laptop: answered by a local model (Ollama), or by a safe built-in fallback |
| **BLOCK** | nothing is sent; the reason is shown |

The audit log stores **metadata only**. Prompt text, detected values and replies are never written anywhere.

College project, VIT Pune (CSE-AI). Everything runs on a normal Windows laptop with free tools only.

## Architecture

```mermaid
flowchart LR
    U([User / React UI]) -->|prompt| API[FastAPI<br/>/v1/scan · /v1/chat]
    subgraph Laptop["Runs locally"]
        API --> D[Detect<br/>regex + validators<br/>MuRIL or spaCy NER<br/>Indian gazetteer]
        D --> R[Risk score<br/>1 - Π 1 - w·c]
        R --> P[Policy<br/>policies.yaml<br/>strongest action wins]
        P -->|SANITIZE| G[Confidence gate<br/>redact ≥ τ_high<br/>LDP noise τ_low..τ_high]
        P -->|BLOCK| X[Nothing sent<br/>reason returned]
        P -->|PRIVATE_ROUTE| O[Ollama local model<br/>or local fallback]
        G --> RT[Router]
        P -->|ALLOW| RT
        RT --> RS[Restore placeholders<br/>in the reply]
        O --> RS
        API -.metadata only.-> A[(SQLite audit log)]
    end
    RT -->|protected text only| C[(Gemini via LiteLLM<br/>or mock)]
    C --> RT
    RS --> U
```

## Setup (once, on a fresh Windows laptop)

You need **Python 3.11** ([python.org](https://www.python.org/downloads/release/python-3119/), tick *Add python.exe to PATH*)
and **Node.js LTS** ([nodejs.org](https://nodejs.org/)). Then, in PowerShell from the repo folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

This creates `backend\.venv`, installs the Python packages, downloads the spaCy model, runs `npm install` and creates
`backend\.env` from `.env.example`. It is safe to run again: finished steps are skipped.

Optional extras:

| What | How |
|---|---|
| Real cloud replies | get a free key at <https://aistudio.google.com/apikey>, then `notepad backend\.env` and fill in `GEMINI_API_KEY=` |
| Real local model for PRIVATE_ROUTE | install [Ollama](https://ollama.com/download), then `ollama pull qwen2.5:3b` |
| Fine-tuned MuRIL NER (better Hinglish names) | run `notebooks/muril_ner_finetune.ipynb` in Google Colab, download `muril-ner.zip`, then `powershell -ExecutionPolicy Bypass -File scripts\install-muril.ps1` |

Without any of these, PromptGate still works: spaCy is used for names, and replies come from a built-in mock.
Every reply says which route and model was really used.

## Start

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

This opens two windows (backend and frontend), waits until `/health` answers, prints a status summary
(NER backend, Gemini, Ollama, demo mode) and opens <http://localhost:5173>. To stop, close the two windows.

- Backend: <http://localhost:8000> (interactive API docs at `/docs`)
- Frontend: <http://localhost:5173>. It is also reachable from a phone on the same Wi-Fi (the start script prints the address).

### Demo mode (no internet needed)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Demo
```

This sets `PROMPTGATE_DEMO_MODE=true`: detection, policy, protection and restore all run normally, but no cloud or
local LLM is called; every reply comes from the built-in mock. Use it when the Wi-Fi is unreliable.

### Sample data for the Audit page

```powershell
backend\.venv\Scripts\python.exe scripts\seed_demo.py           # ~200 metadata rows over the last 7 days
backend\.venv\Scripts\python.exe scripts\seed_demo.py --clear   # remove them again
```

Seeded rows are marked as demo data. The Audit page shows a badge for them and has a **Clear demo data** button.

## Tests

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest; cd ..   # backend unit + API tests
backend\.venv\Scripts\python.exe -m pytest                 # dataset + evaluation tests (repo root)
cd frontend; npm run build; npm run lint; cd ..            # type-check, production build, lint
backend\.venv\Scripts\python.exe tests\e2e_check.py        # end-to-end check of the running app
```

`tests\e2e_check.py` hits every endpoint and every Playground example and prints PASS/FAIL per check.
If no backend is running it starts a temporary demo-mode one on port 8765. With `--spawn` it always does,
which also tests seeding and clearing demo rows without touching your real audit log.

## Evaluation

The **IndicPromptLeak** dataset (`dataset/`, 2,800 generated prompts in English and Hinglish, fake values only) and the
evaluation harness (`eval/`) compare PromptGate with Presidio and LLM Guard, run ablations, and measure selective vs
whole-prompt LDP. Results appear on the **Results** page.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-eval.ps1      # once: evaluation-only packages
backend\.venv\Scripts\python.exe dataset\generator.py                # regenerate the dataset (seed 42)
backend\.venv\Scripts\python.exe eval\run_all.py --quick             # ~50 prompts; full run without --quick
```

See [dataset/README.md](dataset/README.md) and [eval/README.md](eval/README.md) for details.

## Folder structure

```
promptgate/
├─ backend/                 FastAPI app (Python 3.11)
│  ├─ app/
│  │  ├─ main.py            app, lifespan (models loaded + warm-up scan once), routes
│  │  ├─ config.py          settings from backend/.env
│  │  ├─ detection/         regex + validators, context words, NER (MuRIL / spaCy), gazetteer, merge
│  │  ├─ risk.py, policy.py risk score; policies.yaml load / validate / save
│  │  ├─ protect/           typed redaction, selective LDP, restore
│  │  ├─ router.py          Gemini / Ollama / mock, never raises
│  │  └─ audit.py           SQLite metadata log
│  ├─ tests/                pytest
│  ├─ data/                 Indian name/place gazetteer, NER stoplists
│  ├─ models/muril-ner/     fine-tuned MuRIL (gitignored, installed by scripts\install-muril.ps1)
│  └─ policies.yaml         the policy (also editable on the Policy page)
├─ frontend/                React + Vite + TypeScript + Tailwind + shadcn/ui
│  └─ src/pages/            Home, Playground, Chat, Audit, Policy, Results
├─ dataset/                 IndicPromptLeak generator and splits
├─ eval/                    evaluation harness and results
├─ notebooks/               MuRIL NER fine-tuning (Google Colab)
├─ scripts/                 setup.ps1, start.ps1, seed_demo.py, install-muril.ps1, setup-eval.ps1
├─ tests/e2e_check.py       end-to-end check of the running app
├─ DEMO.md                  5-minute demo script
└─ CLAUDE.md                project spec
```

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | NER backend, Gemini, Ollama, demo mode, policy status, warm-up time |
| `POST /v1/scan {text}` | detections, risk, action, protected text (nothing is sent anywhere) |
| `POST /v1/chat {messages}` | scan + route + reply with placeholders restored |
| `GET /v1/audit?limit=100` | recent metadata rows |
| `DELETE /v1/audit/demo` | remove seeded demo rows only |
| `GET /v1/stats` | counts by action, entity type, risk level; daily counts for the last 7 days |
| `GET / PUT /v1/policy` | read / validate and save `policies.yaml` |
| `GET /v1/results` | evaluation result files |
