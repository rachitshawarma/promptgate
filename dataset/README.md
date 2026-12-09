# IndicPromptLeak

Synthetic, fully fake prompts with exact character-offset labels for 14 entity types, in English and
romanised Hinglish. **No real personal data**: names, places and companies come from Faker `en_IN`
and the gazetteer in `backend/data/gazetteer/`; Aadhaar numbers pass Verhoeff, GSTINs carry a correct check
character, PAN/IFSC/UPI/phone/vehicle values only have the right format, API keys have real prefixes and random bodies.

| file | what |
|---|---|
| `templates.yaml` | 76 situations x (English, Hinglish) = 152 positive templates in 6 scenarios + 20 x 2 negative templates |
| `generator.py` | fills the slots, adds noise, writes `train/val/test.jsonl` (seed 42) and `stats.json` |
| `verify_tool.py` | exports the test split for two human checkers, imports corrections, Cohen's kappa |
| `train.jsonl` `val.jsonl` `test.jsonl` | 2000 / 300 / 500 prompts, half English and half Hinglish; 400 / 60 / 100 negatives |

Each line: `{id, split, lang: en|hi, scenario, template_id, text, spans: [{start, end, type, text}], negative, meta}`.

Noise added per prompt: Aadhaar spelling variants (aadhaar/aadhar/adhar), lower/UPPER-case text, informal Hinglish
spelling (he/hai, mera/mere), filler words around the prompt, grouped or ungrouped digits, spaced/hyphenated phones and
vehicle numbers, lowercase PAN/IFSC, and UPI handles outside the configured PSP list (so recall is not artificially perfect).

**Negatives** carry look-alikes that are not sensitive and have no labels: order and invoice numbers, 12-digit numbers
that fail Verhoeff, dummy API keys, version numbers that look like IPv4, tracking numbers, "pan" the cooking utensil.

## Regenerate

```powershell
backend\.venv\Scripts\python.exe dataset\generator.py
```

## Hand-verify the test split (two people)

```powershell
backend\.venv\Scripts\python.exe dataset\verify_tool.py export
# each checker fills their own copy: dataset\verify\test_checker_A.csv / _B.csv
#   verdict: correct | wrong      missing (first row of a prompt): PERSON=Rahul Sharma; PAN=ABCPD1234E
backend\.venv\Scripts\python.exe dataset\verify_tool.py import --a dataset\verify\test_checker_A.csv --b dataset\verify\test_checker_B.csv
```

`import` writes `test.verified.jsonl`, `verify/agreement.json` (Cohen's kappa for span verdicts and for the
"has missing spans" flag) and `verify/disagreements.csv` for the two of you to discuss. `eval\run_all.py` automatically
uses `test.verified.jsonl` when it exists; **final paper numbers must be produced only from that file.**
