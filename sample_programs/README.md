# Sample black-box programs

Each `.c` file here is a **reference source**, kept only so the evaluation module
can measure naming / summary / BLEU quality. The application always analyses the
compiled binary in `bin/`, exactly as it would treat a program whose source is lost.

| Program | Function | Logic |
|---|---|---|
| `billing.c` | `calc(a, b)` | `a * b`, minus 10% when the total is above 1000 |
| `totals.c` | `total(n)` | sum of `0 .. n-1` using a loop |
| `maximum.c` | `bigger(a, b)` | larger of two integers |

`decompiled/<name>.json` holds the Ghidra 12.2 headless export for each program,
so the pipeline can be demonstrated on a machine without Ghidra installed. With
`GHIDRA_HOME` configured the app re-decompiles the uploaded binary instead and
ignores these bundled files.

Ground truth used by the evaluation module lives in `ground_truth.json`.

Build the binaries:

```bash
# Linux / macOS / Git Bash
bash scripts/build_samples.sh

# Windows 11 (cmd)
scripts\build_samples.bat
```
