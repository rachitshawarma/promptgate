# PromptGate: 5-minute demo script

Everything below is clicks in the browser at <http://localhost:5173>. All example values are generated fakes.

## Before the professors arrive (10 minutes earlier)

1. Plug in the laptop charger and set the display to **1366×768** (or let the projector decide). Browser zoom: **100%**,
   or **110%** for a big room.
2. Start PromptGate:
   - Good Wi-Fi: `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`
   - Unreliable or no Wi-Fi: `powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Demo`
3. Read the status summary it prints. Every line should be `[ OK ]`, except possibly *Local LLM* (see the Ollama line below).
4. Fill the Audit charts: `backend\.venv\Scripts\python.exe scripts\seed_demo.py`
5. Optional, 30 seconds: `backend\.venv\Scripts\python.exe tests\e2e_check.py`. It must end with `0 failed`.
6. If Ollama is installed, send one password prompt in **Chat** once, so the local model is already loaded.
   On a laptop CPU its first answer takes 15–25 s, and later answers are faster.
7. Close other tabs and turn on Do Not Disturb.

## The demo (about 5 minutes)

### 0:00 · Home (30 s)
**Click:** nothing. Let the animation run once.

**Say:** "Every day people paste Aadhaar numbers, PAN cards, UPI IDs and API keys into ChatGPT-style tools.
PromptGate sits in between. It scans each prompt **on this laptop**, decides what is safe, protects or blocks the rest,
and only then talks to the cloud. It understands Indian identifiers and Hinglish."

### 0:30 · Playground (2 min)
**Click:** **Playground** in the top bar. The coloured dot on each example shows the action we expect.

1. **Harmless question** → **Scan**
   **Say:** "A normal question. No sensitive data, risk LOW, action **ALLOW**. It goes to the cloud unchanged."
2. **Hinglish payment** → **Scan**
   **Say:** "A real-looking Hinglish message: a name, a UPI ID, a PAN and a phone number. Each one is validated
   (the PAN format, the phone prefix), the risk is CRITICAL, and the policy says **SANITIZE**. On the right is exactly
   what leaves the machine: typed placeholders like `[PAN_1]`. The real values never leave."
   Hover over or tap a highlight to show its confidence and source.
   Then press **Send to AI**: "This is the model's answer. It only ever saw the placeholders. The highlighted values
   were put back on this laptop." (**Copy protected text** puts the safe version on the clipboard, for any AI tool.)
3. **Aadhaar look-alike** → **Scan**
   **Say:** "This 12-digit order number *looks* like an Aadhaar but fails the Verhoeff checksum, so confidence is only 55%.
   We don't block it and we don't trust it either. We add **local differential privacy noise** to just those digits.
   The model still understands the sentence, but the number is no longer the real one."
4. **Code with API key** → **Scan**
   **Say:** "A developer pasting code with an OpenAI key. API keys are CRITICAL, so it is **BLOCKED**.
   Nothing is sent at all."
5. **Password in Hinglish** → **Scan**
   **Say:** "'Mera password … hai'. We catch natural Hinglish phrasing too. Passwords are **PRIVATE_ROUTE**:
   this prompt may only be answered by a model running on this laptop."

### 2:30 · Chat (1 min)
**Click:** **Chat**, then the first suggestion (*Mera PAN … ITR filing …*).

**Say:** "This is a real conversation through PromptGate. The model only saw `[PAN_1]`, and we put the real PAN back
into the answer." Point at the highlighted PAN, then click **Show the model's raw reply**: the model only wrote
`[PAN_1]`. Click the **Sanitised** badge under the message to show *what was actually sent*.

**Click:** **New chat**, then the password suggestion.
**Say:** "Look at the route badge above the answer: this was answered locally, never by the cloud."
(If Ollama is slow, start talking about the badge while it answers. The reply arrives within about 25 s.)

### 3:30 · Audit (40 s)
**Click:** **Audit**.

**Say:** "Every decision is logged for compliance, but **only metadata**: counts, risk scores, route and latency.
No prompt text, no detected values, no replies are ever stored. Average scan latency is a few tens of milliseconds."
Point to the requests you just made at the top of the table (marked `scan` / `chat`, today's bar).

### 4:10 · Policy (30 s)
**Click:** **Policy**. In the **PAN** row change *Action* to **Block**, then **Save**.
Go back to **Playground**, pick **Hinglish payment**, press **Scan**: it is now **BLOCK**.

**Say:** "Security teams control everything from one YAML policy, validated before it is saved."

**Then click:** **Policy → Reset to defaults → Save**, so the policy is back to normal.

### 4:40 · Results (20 s)
**Click:** **Results**.

**Say:** "We built IndicPromptLeak, a 2,800-prompt English and Hinglish benchmark, and compared PromptGate with
Microsoft Presidio and LLM Guard. On the 500-prompt test set PromptGate with our fine-tuned MuRIL reaches F1 0.97
and lets only 11 % of sensitive values reach the cloud, against F1 0.39 and 39 % for Presidio. It also keeps its accuracy
on Hinglish, where the baselines drop."
(The badge at the top shows whether these are preliminary or final numbers.)

**Close:** "PromptGate: detect, decide, protect, and restore, without the sensitive data ever leaving the laptop."

## If something goes wrong

| Problem | What to do |
|---|---|
| **Wi-Fi fails** or Gemini is slow | Close the two PromptGate windows and run `powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Demo`. Everything works offline; replies come from the built-in mock, and the badge says so honestly. |
| Orange "API is not running" bar | The backend window was closed. Run `scripts\start.ps1` again (it reuses whatever is still running). |
| A reply shows **Mock reply · cloud fallback** | Gemini did not answer (no key, quota or network). The line next to the badge says why. Detection and protection are unaffected, which is the point of the demo. |
| Port already in use | `start.ps1` prints the process id. Close that program, or run `Stop-Process -Id <id>`. |
| Phone demo | Phone and laptop on the same Wi-Fi; open the address `start.ps1` printed (`http://192.168.x.x:5173`). Allow Python and Node through the Windows firewall if asked. |

### If Ollama is not installed on demo day

The chat shows a purple **Private route · local fallback** badge. Say this line:

> "The private-route architecture is built and working. You're seeing it here against the local fallback, so nothing
> leaves the laptop. It connects to a real local model just by setting `OLLAMA_MODEL` once Ollama is installed."
