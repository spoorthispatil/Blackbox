# Presentation sample pack

Three upload-ready binaries. Each one was actually run through the pipeline
(offline engine, `LLM_PROVIDER=offline`) and the numbers below are the measured
results of that run — not estimates.

| File | Logic of the hidden function | Function to select | Arity |
|---|---|---|---|
| `billing.elf` | price × quantity, −10 % above 1000 | `calc` | 2 |
| `totals.elf` | sum of `0 … n-1` using a loop | `total` | 1 |
| `maximum.elf` | larger of two integers | `bigger` | 2 |

All three are 64-bit x86-64 ELF executables, ~16 KB, and are analysed by the
**bundled Ghidra 12.2 export** (`ghidra-pre-extracted`) because their
decompilation ships with the project. That is the same path the "📦 sample"
buttons on **Upload Binary** use.

## Measured results (offline, no API key)

| | `billing.elf` | `totals.elf` | `maximum.elf` |
|---|---|---|---|---|
| Analysis engine | ghidra-pre-extracted | ghidra-pre-extracted | ghidra-pre-extracted |
| Functions found | 19 | 19 | 19 |
| Recovered name | `calculate_order_total` | `compute_running_total` | `max_of_two` |
| Probe cases | 48 / 48 pass | 17 / 17 pass | 48 / 48 pass |
| BLEU-4 vs reference | 0.0945 | 0.1023 | 0.1147 |
| Summary cosine | 0.7169 | 0.3623 | 0.6305 |
| Name similarity | 0.32 | 0.385 | 0.00 |
| Pipeline time | 0.41 s | 0.20 s | 0.41 s |

Why the counts differ: the test generator builds 8 fixed cases + a grid, and for
a 1-argument function the grid is the 17 boundary values. The huge
"speed-up factor" on the Evaluation page compares against an assumed 30 minutes
of manual decompiler reading per function — the report labels it as an
assumption, say so if a examiner asks.

`max_of_two` scores 0.00 name similarity simply because the reference name is
`bigger`; the recovered behaviour is still 48/48. That is a good talking point:
**name similarity measures naming, not correctness** — correctness comes from the
probe.

SHA-256 (for integrity / to show the file was not modified):

```
billing.elf  b32523be0c2575f98ee8d1cb6f798a6058886e465b7f06a9759d71b5ef359024
totals.elf   acd7fd96ebb913ada3b4f0d04aff8cd5e7424be8b01e4c864cb80c02a93b544c
maximum.elf  088f7121ec9314cbb278a1dae4d26766455d9d4533209c0b52b36377253b7f41
```

## Suggested 6-minute demo order

1. **billing.elf** — the flagship. Upload → Ghidra Analysis (**19 functions, pick
   `calc`**, the interesting one) → AI Code Reconstruction (recovered
   `calculate_order_total`, condition `total > 1000`) → Function Summaries →
   Probe & Testing (48/48) → Evaluation.
2. **totals.elf** — shows a *loop* instead of an arithmetic condition. Pick
   `total`. Expect `compute_running_total`, condition `limit < 1`, 17/17.
3. **maximum.elf** — shows a *branch-only* function and the honest naming gap
   (`max_of_two` vs `bigger`, similarity 0.00, still 48/48).
4. Then open **Analysis History** to show the three sessions side by side, or
   run **Black-Box API Testing** with `python mock_api/server.py --port 5005`.

Do not let the demo run Module 8 on these binaries — it targets the mock REST
API, not the uploaded file.

## Notes to avoid surprises while presenting

- Select the function on the **Ghidra Analysis** page by name (`calc`, `total`,
  `bigger`). `main` is the argv/printf glue and is not the black-box logic.
- Analysis is fully static and never executes the upload. Module 7 does execute
  the original binary, but only sandboxed with a timeout, and only to compare
  stdout against the recovered code.
- Keep the exact filenames. `_bundle_for()` matches the Ghidra export on the
  file's stem, so `billing.elf` → `decompiled/billing.json`; renaming to
  `mybilling.elf` silently drops you to the objdump fallback.
- Evaluation's BLEU / cosine / naming rows only appear for these three programs,
  because `sample_programs/ground_truth.json` has reference source, summary and
  parameter names for exactly them.
- Any other `.exe`, `.elf`, `.dll`, `.out` or `.bin` still uploads and analyses,
  but through the **objdump fallback**, which shows raw disassembly instead of
  decompiled C — useful for showing the graceful-degradation tier, not for
  showing reconstruction quality.
- Detail-level reference for `billing.elf` (every row, every probe input) is in
  `sample_data/EXPECTED_OUTPUT.md`.
