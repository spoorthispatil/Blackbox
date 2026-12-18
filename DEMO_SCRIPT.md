# Demo run sheet — Black-Box Reverse Engineering using Generative AI

An 8–10 minute live demo for a GenAI course review. Every number below was measured
in this project's preview (Ghidra 11.3.2 headless + JDK 21, `LLM_PROVIDER=offline`)
by running the exact flow described.

**Golden rule:** say what the screen shows, and say what you did *not* verify.
The project's honesty about its limits is a strength, not a weakness — examiners
reward "BLEU is low because the reference uses different naming; correctness is the
48/48 probe" far more than hand-waving.

---

## 0. Before the session starts (do this 10 minutes before)

Terminal 1 — app (this is how the preview runs it):

```bash
GHIDRA_HOME="$PWD/.tools/ghidra_11.3.2_PUBLIC" \
JAVA_HOME="$PWD/.tools/jdk-21.0.13.1+2" \
streamlit run app.py
```

Terminal 2 — mock API, needed only for Module 8:

```bash
python mock_api/server.py
curl -s http://127.0.0.1:5005/health    # expect {"status": "ok", ...}
```

Checklist:

- [ ] **Settings** page says Ghidra `11.3.2` / `ExportDecompiled.java` and a JDK path.
      If it says *not configured*, the demo will only produce objdump disassembly — fix
      `.env` / the exported variables and restart before you present.
- [ ] `sample_data/billing.elf` is on the desktop (or `sample_data/sample-pack.zip`
      with all three: `billing.elf`, `totals.elf`, `maximum.elf`).
- [ ] One **dry run** of the whole flow has been done, so Ghidra is warm and History
      already has a session you can fall back to.
- [ ] Browser zoom ~100 %, sidebar visible, no other tabs.
- [ ] Close the terminal that prints the Ghidra log if it distracts, but know how to
      reopen it (it proves real decompilation happened).

Time budget: 1 min framing · 6 min pipeline · 2 min API + Q&A page · 1 min honesty.

---

## 1. Framing (30–45 s) — Dashboard

**Click:** *Dashboard* (sidebar, already selected on load).

**Say:**

> "We get a compiled program and no source code. Our pipeline recovers readable C
> from it, then — and this is the part that makes it engineering rather than a
> chatbot demo — it **verifies** the recovered code by running it against the original
> binary. Five stages: analyse, generate, transform, probe, refine."

Point at the four cards: programs analysed, functions extracted, test cases passed,
recovery match rate. Then:

> "Everything you see from here is produced by the app in this session — the numbers
> in the cards come from the SQLite history of real runs, not from slides."

---

## 2. Upload (45 s) — Upload Binary

**Click:** *Upload Binary* → sample card **📦 billing** → **▶ Run analysis now**.

**Say:**

> "This is `billing.elf`, a 16 KB x86-64 program whose source we 'lost'. Upload
> validates the file by magic bytes and size, stores it read-only, and never executes
> it. Analysis is purely static."

**Expected on screen:** `20 functions extracted via ghidra-headless`, then the app
jumps to *Ghidra Analysis*.

> "If you want to upload your own program, the panel at the top of every page takes
> any `.elf/.exe/.dll/.out/.bin` and runs analyse and reconstruct in one click. Ghidra
> headless takes about 10 seconds per binary here — that clock is running now, so it's
> live decompilation, not a pre-baked answer."

**If Ghidra is not configured** (you will see a yellow warning instead):
Read it out — "the app tells us exactly which variable is missing and that it will
fall back to objdump assembly, where it refuses to invent C" — then switch to the
pre-analysed session in the sidebar. Do not hide it; the fallback is designed.

---

## 3. Ghidra Analysis (60 s)

**On screen:** Engine card `ghidra-headless`, 20 functions detected, 2 program logic,
~10 s duration.

**Click:** Function dropdown → `calc` (the interesting one; the other is `main`).

**Say:**

> "This is raw Ghidra output — machine-generated pseudo-C. Look at the body:
> `iVar1 = param_1 * param_2;` then `if (1000 < param_1)` and `param_1 - param_1 / 10`.
> The compiler has erased every name and every bit of intent. A human can read the
> multiplication; the discount rule is already guesswork."

Point at "Functions detected 20 / Program logic 2":

> "The other 18 are compiler start-up code and libc stubs — `_start`,
> `register_tm_clones`, `__libc_start_main`. We classify them and skip them, because
> rewriting them as business logic would be noise."

---

## 4. AI Code Reconstruction (90 s) — the centrepiece

**Click:** *AI Code Reconstruction* → in **Functions to reconstruct** keep `calc`
→ **🧠 Reconstruct selected**.

**Expected:** `calc → calculate_order_total`, plus `recovered_main` if you also
select `main`. Confidence card appears.

**Say while it renders:**

> "The model is given the decompiled body, the signature and its callers, and is
> instructed never to invent behaviour that is not in the decompiled code. When there
> is no API key it uses the deterministic rule engine — same interface, no network —
> so the reproduction is identical on any machine."

**Then read the recovered function aloud:**

> "`calculate_order_total(unit_price, quantity)` — multiply, and if the total exceeds
> 1000, take 10 % off. That sentence does not exist anywhere in the binary; it was
> reconstructed from the arithmetic and the branch."

Point at the summary, conditions (`total > 1000`) and important variables panels:

> "The summary and the condition list are generated from the same evidence, and
> they sit next to the code so a reviewer can check them."

**Transition line (important):**

> "Any of this could be plausible nonsense. That's why the next screen exists."

---

## 5. Function Summaries (30 s)

**Click:** *Function Summaries* → **📝 Generate / refresh all summaries**.

**Say:**

> "Plain-English descriptions per function, stored with the code. This is what the
> Q&A module later retrieves from, so answers stay grounded in the recovered code
> instead of the model's general knowledge."

---

## 6. Probe & Testing (90 s) — the correctness argument

**Click:** *Probe & Testing* → Function under test `calculate_order_total` →
**🧪 Run comparison**.

**Expected:** `48/48 test cases match`, Match rate `100.0%`, table of
input / original output / recovered output / PASS.

**Say:**

> "We generate 48 integer inputs — boundary values, zero, negatives, and a grid
> around the discount threshold — then compile the recovered function into a harness,
> run it and run the original binary on the same inputs in an isolated sandbox with a
> 5-second timeout and CPU/memory limits, and diff `stdout`."

> "48 out of 48 identical outputs. This is behavioural evidence, not a proof of
> equivalence — it's a sampled test, and the UI says exactly that."

If an examiner asks why `main` isn't tested:

> "`main` is `argc`/`argv` and stdio glue; the harness feeds integers through `argv`,
> so testing it would compare unrelated things. We probe the logic function."

**Optional 20-second wow:** edit one line of the recovered code (e.g. change `/ 10` to
`/ 4`), press **Run comparison** again → failures appear → next slide fixes it.

---

## 7. AI Refinement (45 s) — the feedback loop

**Click:** *AI Refinement* → **🔁 Run refinement loop**.

**Expected:** Baseline `48/48`, Iterations `0`, Best version `v0`,
note *"All generated cases already match; no refinement was required."*

**Say:**

> "If a probe case failed, the mismatch is sent back to the model, which diagnoses the
> difference, returns a corrected function, and we re-probe — up to three iterations,
> every version kept under `storage/analyses/<session>/versions/`. Here nothing failed,
> so the honest result is zero iterations and the original code preserved. The loop is
> wired and tested with deliberately broken code; it just has no work to do."

---

## 8. Black-Box API Testing (90 s) — a second, non-binary target

**Click:** *Black-Box API Testing* → confirm the green *mock API reachable* line
→ **🔎 Probe the API** for `/api/refund`.

**Expected:** 78 requests · thresholds `days: 31, 61` · R² `1.0` ·
holdout `100.0%` (20/20).

**Say:**

> "Same black-box idea, different target: an undocumented HTTP API. We only see
> request and response. The probe sweeps inputs one factor at a time, induces a
> piecewise-linear model with breakpoints, then validates on held-out inputs it never
> fitted on. It found refund policy changes at day 31 and day 61 — full, half, none —
> and got 20 of 20 unseen cases right."

Then switch Endpoint to `/api/price` → **Probe the API** again:

> "40 requests, discount steps at quantity 10, 20 and 50, 10 of 10 held out."

Point at *Inferred hypothesis* → *LLM hypothesis (not numerically validated)*:

> "The numeric model is validated; the prose hypothesis is labelled as not validated.
> We keep those two claims separate on purpose."

Ask the examiner to call the API themselves in a browser or curl — it takes 5 s and
proves the responses are real.

---

## 9. Ask AI (45 s)

**Click:** *Ask AI* → suggested question **"Which function applies the discount?"**

**Expected answer:** names `calculate_order_total` (was `calc`), the ×/discount rule,
condition `total > 1000`, caption `sources: calculate_order_total · engine: heuristic`.

**Say:**

> "Retrieval over the recovered functions and summaries — the answer is grounded in
> this session's code, and the caption shows which functions it used."

Then type **"Does it read a config file?"**

> "It says the program has no file access instead of inventing one. Refusing is a
> feature: a reverse-engineering assistant that guesses is worse than useless."

---

## 10. Evaluation (60 s)

**Click:** *Evaluation* → **📊 Evaluate this session**.

**Expected:** matching outputs `48/48`, `100.0%` · BLEU-4 `0.0945` ·
summary cosine `0.7169` · naming `calc → calculate_order_total`, similarity `0.32` ·
QA accuracy until you score answers · efficiency with the assumed 30 min baseline.

**Say:**

> "Four families of metrics: functional equivalence from the probe, naming similarity
> against the reference source, summary cosine, and BLEU-4 for code. BLEU is low —
> 0.09 — because the reference is terse and the recovered code uses different names
> and comments. That is exactly why correctness is decided by the probe, not by text
> similarity. Download both the Markdown report and the JSON."

If asked about the speed-up factor:

> "It compares 0.4 s of pipeline against an assumed 30 minutes of manual decompiler
> reading per function. It's an assumption and the report labels it as one — I won't
> quote it as a measurement."

---

## 11. History + Settings (30 s) — reproducibility

**Click:** *Analysis History* → show the session rows (file, functions, tests, status);
**Open this session** re-selects it.

**Click:** *Settings* → Ghidra `11.3.2` at the `.tools` path, exporter
`ExportDecompiled.java`, JDK path, LLM `offline`.

**Say:**

> "Config is environment-driven: `GHIDRA_HOME` and `JAVA_HOME` select the decompiler,
> a key switches from the deterministic engine to a real model, and no credential is
> in the code. On a machine without Ghidra the app tells you it is showing objdump
> disassembly and reconstructs nothing rather than faking a result — that behaviour is
> documented in README section 2 and tested."

---

## 12. Close (30 s)

> "Ten working modules: upload and validation, Ghidra analysis with two honest
> fallbacks, LLM reconstruction, summaries, sandboxed probing, a refinement loop,
> black-box API rule induction, grounded Q&A, and quantitative evaluation over three
> sample binaries. Two things I did not verify live: real OpenAI/Anthropic calls —
> there is no key in this environment, every call site has a tested offline path — and
> the Windows Ghidra launcher. Everything else you just watched ran on this machine."

---

## Likely examiner questions — short answers

| Question | Answer |
|---|---|
| "Is the AI hallucinating the code?" | The probe compiles and runs it against the original binary on 48 generated inputs; the reconstructor is constrained to the decompiled body. BLEU/cosine measure language, the probe measures behaviour. |
| "Why only 2 of 20 functions?" | 18 are compiler start-up and libc stubs (`_start`, `register_tm_clones`, `__libc_start_main`). They are classified and skipped — rewriting them would be noise. |
| "Why is BLEU 0.09 / name similarity 0.32?" | Text overlap with a terse reference: different names, comments and idioms. `maximum.elf` scores 0.00 name similarity (`max_of_two` vs `bigger`) yet still passes 48/48 — naming ≠ correctness. |
| "Why is the speed-up 4,000×?" | It is measured pipeline time versus an *assumed* 30 min/function manual baseline. Labelled an assumption; don't treat it as a benchmark. |
| "What if I upload a random binary?" | The preview decompiles it live with Ghidra in ~10–15 s. Without Ghidra it shows objdump disassembly and explicitly reconstructs nothing. |
| "Is the sample API rigged?" | The probe only sees HTTP responses; the hidden rules are in `mock_api/server.py` and are never passed to the inducer. It validates on held-out inputs. |
| "Windows?" | `analyzeHeadless.bat` is the same command with a different launcher, documented for JDK 25 + Ghidra 12.2; only the Linux path was executed here. |
| "Security/ethics?" | Static analysis only — uploads are never executed. Probe runs are sandboxed (timeout + rlimits). Only analyse software you are authorised to inspect. |
| "No internet / no API key?" | Fully offline: deterministic reconstruction engine + local mock API + bundled Ghidra exports. |

---

## If something breaks

| Symptom | Recovery line / action |
|---|---|
| Analysis spinner > 60 s | "Ghidra is analysing a fresh binary; the first import is the slow one." If it fails, open the **Engine fallback log** expander and read the error — it names the missing variable. |
| "No probeable function" | You opened Probe before reconstructing `calc`. Go back to *AI Code Reconstruction*, reconstruct, return. |
| Mock API red | Start `python mock_api/server.py`; if you can't, skip Module 8 and say the API module needs its local server. |
| Wrong numbers on screen | Say the measured value and move on; timings and session ids legitimately vary. Never read a number you haven't seen on screen. |
| App restarted / state lost | Sidebar → pick an older session from **Analysis session**; every result is persisted under `storage/analyses/`. |
| Everything is objdump | Ghidra env vars are missing: use a pre-analysed session, and use the warning as the teaching point about the fallback. |

---

## Files to have ready

- `sample_data/billing.elf` (flagship), `totals.elf` (loop), `maximum.elf` (branch only)
- `sample_data/sample-pack.zip` (all three, if you want to hand out copies)
- `sample_data/EXPECTED_OUTPUT.md` (per-module expected values, in case a card differs)
- `sample_data/SAMPLES.md` (measured table for all three samples + SHA-256)
