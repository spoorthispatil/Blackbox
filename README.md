# Black-Box Reverse Engineering using Generative AI

An NLP + Generative-AI pipeline for understanding closed software. Upload a compiled
program, decompile it with Ghidra, have an LLM rewrite the cryptic output as readable
commented C with meaningful names, verify the recovered code against the original
binary, feed mismatches back to the model, and ask questions about the program in
plain English.

Gen AI Project · KLE Technological University

---

## What works right now

| # | Module | Status |
|---|---|---|
| 1 | Dashboard (stats, history, pipeline status) | ✅ tested |
| 2 | Binary upload + validation + sessions | ✅ tested |
| 3 | Ghidra headless analysis + bundled export + objdump fallback | ✅ tested with **real Ghidra headless** — Ghidra 11.3.2 + Temurin JDK 21 on Linux, and Ghidra 12.2 + JDK 25 on Windows (19 functions extracted) |
| 4 | AI code reconstruction (LLM + deterministic engine) | ✅ tested, 100% behavioural match on 3 samples |
| 5 | Function summaries | ✅ tested |
| 6 | Probe & testing (compile, run, compare) | ✅ tested, timeout + rlimits |
| 7 | AI refinement loop with version history | ✅ tested with no-mismatch and mismatch cases; LLM correction needs an API key |
| 8 | Black-box API probing with rule induction | ✅ tested against the bundled mock API (91.7% held-out accuracy) |
| 9 | Natural-language Q&A grounded in recovered code | ✅ tested, refuses unknown questions |
| 10 | NLP + performance evaluation (BLEU, cosine, naming, QA, efficiency) | ✅ tested |

Live LLM calls are the one thing not executed here (no API key in this environment);
the deterministic engine covers every LLM call site, so the pipeline still runs, and
setting a key switches to the model automatically.

---

## 1. Requirements

- Python 3.10+ (tested on 3.12)
- A C compiler for the probe: `gcc` (Windows: MSYS2 / MinGW-w64)
- **Ghidra + a matching JDK** for live decompilation of uploaded binaries.
  Ghidra 11.3.2 runs on **JDK 21**; Ghidra 12.2 requires **JDK 25** (it refuses older
  JDKs with `unsupported java version`). Optional in the sense that the app still runs
  without it — the bundled samples use shipped exports and other binaries fall back to
  objdump assembly (see section 8).
- An OpenAI or Anthropic API key (optional; offline engine works without one)

## 2. Ghidra setup used in this project's preview

The preview/demo of this project runs a **self-contained toolchain inside the project
folder**, so Ghidra never has to be installed system-wide and the exact versions are
reproducible:

```
.tools/
├── jdk-21.0.13.1+2/          Temurin JDK 21 (Ghidra 11.3.2 supports JDK 17–21)
└── ghidra_11.3.2_PUBLIC/     Ghidra 11.3.2 headless
```

`.tools/` is git-ignored (it is ~1 GB), so it is never committed. Nothing else in the
project depends on those paths — they only matter through `GHIDRA_HOME`/`JAVA_HOME`.

### 2.1 Recreate it (Linux x86-64)

```bash
# a JDK: either the distro package or a Temurin tarball unpacked into .tools/
sudo apt install -y openjdk-21-jdk unzip
# Temurin alternative (any recent 21.0.x tarball):
#   mkdir -p .tools && tar -xzf OpenJDK21U-jdk_x64_linux_hotspot_*.tar.gz -C .tools

# Ghidra 11.3.2: download ghidra_11.3.2_PUBLIC_*.zip from
# https://github.com/NationalSecurityAgency/ghidra/releases and unpack it into .tools/
unzip -q ghidra_11.3.2_PUBLIC_*.zip -d .tools/
```

Check the layout — Ghidra's launcher must be where the app expects it:

```bash
ls .tools/ghidra_11.3.2_PUBLIC/support/analyzeHeadless
.tools/jdk-21.0.13.1+2/bin/java -version
```

### 2.2 Point the app at it

Either put the two absolute paths in `.env` (see section 4):

```ini
GHIDRA_HOME=/abs/path/to/project/.tools/ghidra_11.3.2_PUBLIC
JAVA_HOME=/abs/path/to/project/.tools/jdk-21.0.13.1+2
```

or export them for the process that runs Streamlit (this is what the preview does):

```bash
GHIDRA_HOME="$PWD/.tools/ghidra_11.3.2_PUBLIC" \
JAVA_HOME="$PWD/.tools/jdk-21.0.13.1+2" \
streamlit run app.py --server.address 0.0.0.0 --server.port 3000 --server.headless true
```

Restart Streamlit after changing either variable — `config.py` reads them at import.

### 2.3 Verify it is live

- **Settings** page: the Ghidra card shows `configured`, its version (`11.3.2`), the
  detected `exporter` (`ExportDecompiled.java`) and the `JAVA_HOME` in use.
- **Binary analysis** page: after *Run analysis* the Engine card reads
  `ghidra-headless` and a freshly uploaded binary returns pseudo-C bodies.
- A 20-function ELF takes roughly 10–15 s on this toolchain; anything much faster
  means a bundled export or objdump was used instead.

> Ghidra 12.2 + JDK 25 works the same way — only the two paths change. The app never
> pins a version; it uses whatever `GHIDRA_HOME` points at.

## 3. Install

```bash
# from the project folder
python -m venv .venv

# Windows 11
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Windows compiler (one time, in an MSYS2 UCRT64 shell):

```bash
pacman -S mingw-w64-ucrt-x86_64-gcc
```

For live Ghidra decompilation on Windows, install a JDK 25 (Temurin 25 or Oracle JDK 25)
if you use Ghidra 12.2, and set `JAVA_HOME` to it; Ghidra 12.2 will not launch under
JDK 17/21. Ghidra 11.3.2 is happy with JDK 21.

## 4. Configure

```bash
# Windows
copy .env.example .env
# Linux / macOS
cp .env.example .env
```

Edit `.env`:

```ini
# Use a real model, or leave "offline" for the built-in engine
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini

# Live Ghidra decompilation (absolute paths; JDK must match the Ghidra version)
GHIDRA_HOME=C:\ghidra_12.2_PUBLIC_20261016\ghidra_12.2_PUBLIC
JAVA_HOME=C:\Program Files\Eclipse Adoptium\jdk-25.0.5.8-hotspot
```

`.env` is git-ignored. No key is ever hard-coded; nothing is printed in the UI.

## 5. Build the sample "black boxes"

```bash
# Linux / macOS / Git Bash
bash scripts/build_samples.sh

# Windows 11 cmd
scripts\build_samples.bat
```

This compiles `billing.c`, `totals.c`, `maximum.c` into `sample_programs/bin/`.

## 6. Run

Terminal 1 — the app:

```bash
streamlit run app.py
```

Opens http://localhost:8501.

Terminal 2 — only for Module 8 (black-box API probing):

```bash
python mock_api/server.py
```

## 7. Demo script (5 minutes)

1. **Upload Binary** → click the `billing` sample → *Validate & create session* → *Run analysis now*.
2. **Ghidra Analysis** → 2 functions, raw Ghidra output (`iVar1 = param_1 * param_2;`).
3. **AI Code Reconstruction** → *Reconstruct selected* → `calculate_order_total(unit_price, quantity)`
   beside the decompiled original, with summary + conditions.
4. **Probe & Testing** → *Run comparison* → 48/48 PASS, 100% match, comparison table.
5. **AI Refinement** → shows the baseline and explains that no correction is needed.
   (To see a correction attempt, break a function's code in `recovered.json` or use an API key.)
6. **Ask AI** → "Which function applies the discount?" → grounded answer.
7. **Evaluation** → functional %, BLEU, summary cosine, naming, efficiency, charts; download report.
8. **Black-Box API Testing** → start the mock API → *Probe the API* → thresholds at days 31/61,
   held-out accuracy, inferred hypothesis.

The upload panel at the top of every page also takes **any** compiled program
(`.elf/.exe/.dll/.out/.bin`) and runs analyse → reconstruct in one click.

## 8. How the pipeline works

```
upload → validate (magic bytes, size, extension)
      → analysis    Ghidra headless → analysis.json (functions, signatures, decompiled C)
      → generate    LLM (or rule engine) → readable C + names + summary
      → transform   harness main(argc, argv) → gcc → isolated execution
      → probe       original binary vs recovered binary on generated inputs → PASS/FAIL
      → refine      failures → LLM diagnosis → corrected version → re-probe (versions kept)
      → evaluate    functional match, BLEU-4, embedding/token cosine, naming, QA, efficiency
```

### Analysis engines (in priority order)

1. **Ghidra headless** — used when `GHIDRA_HOME` is set. Calls
   `support/analyzeHeadless` with `scripts/ExportDecompiled.java`, which exports every
   function (name, address, signature, decompiled C, callers, callees) as JSON.
   Ghidra 11.3+ removed Jython, so the exporter is a Java script;
   `scripts/ghidra_headless.py` is kept for older installs.
2. **Bundled Ghidra exports** — `sample_programs/decompiled/*.json`, produced by
   running Ghidra headless on the sample binaries with that same exporter, and shipped
   so the demo runs without Ghidra installed. Only the three bundled samples match here.
3. **objdump fallback** — real symbol/function discovery plus raw x86 assembly for
   uploaded ELF binaries.

The UI always shows which engine produced the data.

### What the objdump fallback means (fresh installs)

This is deliberate and visible, never silent:

- objdump output is **assembly, not pseudo-C**. The app does not rewrite it into C and
  does not invent code, so an objdump-only session reconstructs **zero** functions.
- **Upload a binary** shows the fallback explanation before analysis (which variable is
  missing: `GHIDRA_HOME` and/or `JAVA_HOME`).
- **Binary analysis** shows a warning banner naming the engine, plus the Engine card
  reading `objdump-fallback`, and the *Engine fallback log* expander lists why Ghidra
  was skipped.
- **AI Code Reconstruction** and the inline upload result repeat that only disassembly
  exists and how to enable Ghidra. Probe & refinement need recovered code, so they stay
  empty rather than pretending.
- Setting `GHIDRA_HOME` + `JAVA_HOME` and re-running the analysis (or re-uploading)
  replaces the disassembly with real decompiled C.

## 9. Safety

- Uploads are validated by magic bytes (`ELF`, `MZ`), extension and size, then stored read-only.
- Analysis is static: uploaded binaries are **not executed**.
- Probe execution goes through `utils/security.run_sandboxed`: 5 s timeout,
  CPU/memory/file-size rlimits, private working directory, minimal environment.
  For real-world use, swap that one function for a container/firejail/VM.
- Only analyse programs and APIs you are authorised to inspect.
- Test inputs are generated, so passing them is behavioural evidence, **not proof of
  functional equivalence**. The UI and reports say so explicitly.

## 10. Tests

```bash
pytest -q
```

Covers upload validation, reconstruction (compiles + expected names), required test
cases, probe PASS/FAIL detection, refinement versioning, QA grounding and evaluation
metrics. Tests that need `gcc` skip automatically when it is missing.

## 11. Project layout

```
app.py                     Streamlit entry point
config.py                  env-driven configuration
backend/                   analysis, AI, probing, evaluation (no UI code)
frontend/                  Streamlit pages (no business logic)
mock_api/server.py         undocumented Flask API for Module 8
sample_programs/           sample C sources, binaries, Ghidra exports, ground truth
scripts/                   ghidra post-script, sample build, recovered-code compiler
tests/                     pytest suite
utils/                     logging, files, security/sandbox
storage/                   sessions, reports, SQLite history (runtime data)
.tools/                    local JDK + Ghidra for the preview (git-ignored)
```

## 12. Troubleshooting

| Symptom | Fix |
|---|---|
| `Ghidra is not configured` | Set `GHIDRA_HOME` (and `JAVA_HOME`) in `.env` and restart; until then the app says it is using bundled exports / objdump. |
| Uploads reconstruct nothing and the Engine card says `objdump-fallback` | Ghidra is not active: check `GHIDRA_HOME` points at the folder containing `support/`, that `JAVA_HOME` is set, and restart Streamlit. |
| `No C compiler found` | Install gcc (MSYS2 on Windows) and make sure it is on `PATH`. |
| `Mock API unreachable` | Start `python mock_api/server.py` and check `http://127.0.0.1:5005/health`. |
| LLM errors shown in the UI | The offline engine is used automatically; check the key in `.env` and restart. |
| `analyzeHeadless not found` | `GHIDRA_HOME` must point to the folder containing `support/` (e.g. `.tools/ghidra_11.3.2_PUBLIC`). |
| `unsupported java version` / `no TTY detected` | Version mismatch: Ghidra 12.2 needs JDK 25, Ghidra 11.3.2 needs JDK 17–21. Point `JAVA_HOME` at the matching JDK. |
| Ghidra settings card shows no version | The card reads `Ghidra/application.properties`; a custom Ghidra layout without it will show only `configured`. Analysis still works. |
| Upload rejected | Only ELF/PE executables up to `MAX_UPLOAD_MB`; scripts are refused. |

## 13. Honest limitations

- Live LLM calls (reconstruction, refinement, Q&A, hypothesis writing) are integrated
  but were not executed here (no API key). Every call site has a tested offline path.
- Ghidra headless was executed here on Linux x86-64 (11.3.2 + JDK 21; 12.2 + JDK 25 on
  Windows); the Windows `analyzeHeadless.bat` branch is the same command with a
  different launcher and was not run in this environment.
- Functional equivalence is checked on generated inputs only.
- Naming/summary scores are compared to reference sources for the three bundled samples.
- The efficiency "manual baseline" is an assumption, not a measured value.
