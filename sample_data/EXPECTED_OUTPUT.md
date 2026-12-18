# Sample data and expected output — `billing`

Every value below was produced by the project's own offline pipeline on
2026-11-18 (session `20261118-162110-77a085`),
on the same binary you are uploading. Nothing is hand-written or estimated.

---

## 1. The sample data (the file you upload)

| Item | Value |
|---|---|
| Upload file name | `billing.elf` |
| Size | 16,040 bytes (15.7 KB) |
| Format detected | ELF |
| Architecture detected | x86-64 |
| SHA-256 | `b32523be0c2575f98ee8d1cb6f798a6058886e465b7f06a9759d71b5ef359024` |
| Original sample path | `sample_programs/bin/billing` (byte-identical copy) |

It is an unstripped 64-bit x86-64 PIE ELF. The app validates it by magic bytes,
stores it read-only in its own session and analyses it statically; it is never
executed during analysis.

**Reference source** (kept in `sample_programs/billing.c`; the application only
uses it to score naming/summary quality — the analysis itself treats the binary
as a black box):

```c
#include <stdio.h>
#include <stdlib.h>

int calc(int a, int b) {
    int t = a * b;
    if (t > 1000)
        t = t - (t * 10 / 100);
    return t;
}

int main(int argc, char *argv[]) {
    if (argc != 3) return 1;
    printf("%d\n", calc(atoi(argv[1]), atoi(argv[2])));
    return 0;
}
```

**The 8 hand-written specification inputs** used by test generation
(plus 40 grid cases, 48 in total):

`(200, 6)` · `(10, 100)` · `(11, 91)` · `(0, 0)` · `(1, 1)` · `(50, 21)` · `(-5, 300)` · `(1000, 1)`

---

## 2. Expected output, module by module

### Module 2 — Upload

| Card | Expected |
|---|---|
| Format | `ELF` |
| Architecture | `x86-64` |
| Size | 15.7 KB |
| SHA-256 | `b32523be0c25…` (first 12 chars shown) |

Messages: *Validated ELF binary (x86-64).* and *Session &lt;id&gt; created; file stored read-only.*

### Module 3 — Ghidra analysis

| Card | Expected |
|---|---|
| Functions detected | **19** |
| Engine | `ghidra-pre-extracted` (engine_used = `bundle`) |
| Language | `x86:LE:64:default` |
| Image base | `00100000` |

Function under test: `calc` at address `00101169`, signature `undefined calc()`.

A warning listing *"Ghidra is not configured…"* is **expected** when `GHIDRA_HOME`
is unset: the app then uses the pre-extracted Ghidra 12.2 export shipped for the
sample. With `GHIDRA_HOME` + `JAVA_HOME` set, the engine card reads
`ghidra-headless` and the function set comes from your live analysis of this binary
(the count can differ slightly from 19 if your Ghidra version is not 12.2).

### Module 4 — AI reconstruction

| Item | Expected |
|---|---|
| Recovered name | `calculate_order_total` (was `calc`) |
| Parameters | `unit_price, quantity` |
| Condition | `total > 1000` |
| Engine | `heuristic` (offline deterministic engine; `llm` once a key is set) |
| Confidence | 0.8 |

```c
int calculate_order_total(int unit_price, int quantity) {
    int total = unit_price * quantity;
    /* bulk discount: once the total exceeds 1000, reduce it by 10% */
    if (total > 1000) {
        total = total - total / 10;
    }
    return total;
}
```

### Module 5 — Function summaries

The summary shown for `calculate_order_total`:

> This function multiplies unit_price by quantity to compute the order total. If the total is strictly greater than 1000, it reduces the total by 10% and returns the adjusted amount; below that threshold the total is returned unchanged. The decompiled code performs the reduction as `param_1 - param_1 / 10`, which uses integer division, so the discount is truncated rather than rounded. The reconstruction keeps that exact expression, which is what makes the boundary cases agree with the original binary.

Important variables: `unit_price` (input parameter), `quantity` (input parameter),
`total` (accumulated order total). Condition: `total > 1000`.
Summary engine: `heuristic`.

### Module 6 — Probe & testing

Function under test `calculate_order_total`, 2 integer parameters.

| Card | Expected |
|---|---|
| Test cases | **48** |
| Passed | **48** |
| Failed | **0** |
| Match rate | **100.0%** |

The 8 specification cases first, then the full 48-case comparison
(original output vs. recovered output — all identical):

| Inputs | Original output | Recovered output | Status |
|---|---|---|---|
| `200, 6` | 1080 | 1080 | PASS |
| `10, 100` | 1000 | 1000 | PASS |
| `11, 91` | 901 | 901 | PASS |
| `0, 0` | 0 | 0 | PASS |
| `1, 1` | 1 | 1 | PASS |
| `50, 21` | 945 | 945 | PASS |
| `-5, 300` | -1500 | -1500 | PASS |
| `1000, 1` | 1000 | 1000 | PASS |
| `0, 1` | 0 | 0 | PASS |
| `0, 6` | 0 | 0 | PASS |
| `0, 21` | 0 | 0 | PASS |
| `0, 91` | 0 | 0 | PASS |
| `0, 100` | 0 | 0 | PASS |
| `0, 300` | 0 | 0 | PASS |
| `0, 2` | 0 | 0 | PASS |
| `0, 46341` | 0 | 0 | PASS |
| `1, 0` | 0 | 0 | PASS |
| `1, 6` | 6 | 6 | PASS |
| `1, 21` | 21 | 21 | PASS |
| `1, 91` | 91 | 91 | PASS |
| `1, 100` | 100 | 100 | PASS |
| `1, 300` | 300 | 300 | PASS |
| `1, 2` | 2 | 2 | PASS |
| `1, 46341` | 41707 | 41707 | PASS |
| `10, 0` | 0 | 0 | PASS |
| `10, 1` | 10 | 10 | PASS |
| `10, 6` | 60 | 60 | PASS |
| `10, 21` | 210 | 210 | PASS |
| `10, 91` | 910 | 910 | PASS |
| `10, 300` | 2700 | 2700 | PASS |
| `10, 2` | 20 | 20 | PASS |
| `10, 46341` | 417069 | 417069 | PASS |
| `11, 0` | 0 | 0 | PASS |
| `11, 1` | 11 | 11 | PASS |
| `11, 6` | 66 | 66 | PASS |
| `11, 21` | 231 | 231 | PASS |
| `11, 100` | 990 | 990 | PASS |
| `11, 300` | 2970 | 2970 | PASS |
| `11, 2` | 22 | 22 | PASS |
| `11, 46341` | 458776 | 458776 | PASS |
| `50, 0` | 0 | 0 | PASS |
| `50, 1` | 50 | 50 | PASS |
| `50, 6` | 300 | 300 | PASS |
| `50, 91` | 4095 | 4095 | PASS |
| `50, 100` | 4500 | 4500 | PASS |
| `50, 300` | 13500 | 13500 | PASS |
| `50, 2` | 100 | 100 | PASS |
| `50, 46341` | 2085345 | 2085345 | PASS |

Coverage note: *48 cases generated (sources: grid, specification). Passing these cases is behavioural evidence for the tested inputs only; it is not proof of functional equivalence.*

### Module 7 — AI refinement loop

| Card | Expected |
|---|---|
| Baseline | **48/48** |
| Iterations run | **0** (nothing to fix) |
| Best version | v0 |
| Final | **48/48 = 100.0%** |

Note: *All generated cases already match; no refinement was required.*
(If you edit the recovered code to break a branch and re-run, the loop performs
up to 3 iterations and reports each version's pass count.)

### Module 8 — Black-box API probing

Both endpoints are probed against the bundled mock API (start it first:
`python mock_api/server.py`).

| Endpoint | Requests | Thresholds found | Fit R² | Holdout | Validated |
|---|---|---|---|---|---|
| `/api/refund` | 78 | `days`: [31, 61] | 1.0 | 20/20 (100.0%) | True |
| `/api/price` | 40 | `quantity`: [10, 20, 50] | 1.0 | 10/10 (100.0%) | True |

Expected hypothesis text for `/api/refund`:

```text
Observed rules for `refund_amount`:
- `days` has behaviour changes at 31, 61.
- The response is explained by a piecewise-linear model (R² = 1.0 over 78 observations), with one term per parameter and one term per detected threshold.
- On 20 held-out inputs the induced model predicted 20 within tolerance (100.0%).
```

`/api/price` states the same pattern for `total`, with behaviour changes at 10, 20, 50.

Representative `/api/refund` request/response pairs:

| Request parameters | Response |
|---|---|
| amount=1000, days=10, member=0 | days_remaining=20, loyalty_bonus=0, policy=full, refund_amount=1000 |
| amount=1000, days=0, member=0 | days_remaining=30, loyalty_bonus=0, policy=full, refund_amount=1000 |
| amount=1000, days=1, member=0 | days_remaining=29, loyalty_bonus=0, policy=full, refund_amount=1000 |
| amount=1000, days=15, member=0 | days_remaining=15, loyalty_bonus=0, policy=full, refund_amount=1000 |
| amount=1000, days=29, member=0 | days_remaining=1, loyalty_bonus=0, policy=full, refund_amount=1000 |
| amount=1000, days=30, member=0 | days_remaining=0, loyalty_bonus=0, policy=full, refund_amount=1000 |
| amount=1000, days=31, member=0 | days_remaining=0, loyalty_bonus=0, policy=half, refund_amount=500 |
| amount=1000, days=45, member=0 | days_remaining=0, loyalty_bonus=0, policy=half, refund_amount=500 |
| amount=1000, days=60, member=0 | days_remaining=0, loyalty_bonus=0, policy=half, refund_amount=500 |
| amount=1000, days=61, member=0 | days_remaining=0, loyalty_bonus=0, policy=none, refund_amount=0 |
| amount=1000, days=90, member=0 | days_remaining=0, loyalty_bonus=0, policy=none, refund_amount=0 |
| amount=1000, days=10, member=1 | days_remaining=20, loyalty_bonus=50, policy=full, refund_amount=1050 |

Representative `/api/price` request/response pairs:

| Request parameters | Response |
|---|---|
| quantity=10, unit_price=100 | discount_percent=5, shipping=0, subtotal=1000, tax=171, total=1121 |
| quantity=0, unit_price=100 | discount_percent=0, shipping=25, subtotal=0, tax=0, total=25 |
| quantity=1, unit_price=100 | discount_percent=0, shipping=25, subtotal=100, tax=18, total=143 |
| quantity=5, unit_price=100 | discount_percent=0, shipping=25, subtotal=500, tax=90, total=615 |
| quantity=9, unit_price=100 | discount_percent=0, shipping=0, subtotal=900, tax=162, total=1062 |
| quantity=19, unit_price=100 | discount_percent=5, shipping=0, subtotal=1900, tax=324, total=2129 |
| quantity=20, unit_price=100 | discount_percent=10, shipping=0, subtotal=2000, tax=324, total=2124 |
| quantity=49, unit_price=100 | discount_percent=10, shipping=0, subtotal=4900, tax=793, total=5203 |
| quantity=50, unit_price=100 | discount_percent=20, shipping=0, subtotal=5000, tax=720, total=4720 |
| quantity=100, unit_price=100 | discount_percent=20, shipping=0, subtotal=10000, tax=1440, total=9440 |

Cross-check against the mock API's actual hidden rules (these are what the probe
is supposed to rediscover, not something it is given):

- **refund**: `days ≤ 30` → full refund; `31 ≤ days ≤ 60` → half; `days ≥ 61` → none;
  members get an extra 5% of the refundable amount; `days_remaining = max(0, 30 − days)`.
- **price**: quantity discount 5% at ≥ 10, 10% at ≥ 20, 20% at ≥ 50; shipping 25 when
  the discounted subtotal is ≤ 500; 18% tax on the discounted subtotal.

### Module 9 — Ask AI about the recovered program

Ask the suggested question **“Which function applies the discount?”**. Expected shape:

> Based on the recovered functions in this session:
>
> - `calculate_order_total` (was `calc`): …it reduces the total by 10%…
>   Conditions: total > 1000.
>
> This answer is grounded in the function summaries generated from the decompiled code.

Expected caption: `sources: calculate_order_total · engine: heuristic`.
Asking about something absent from the program (e.g. "Does it read a file?")
produces an explicit "not found in the recovered code" answer instead of a guess.

### Module 10 — Evaluation

| Section | Expected |
|---|---|
| Functional equivalence | 48/48 (100.0%) |
| Naming | `calc` → `calculate_order_total`, similarity 0.32, exact match false |
| Parameters vs. reference | `unit_price, quantity` vs. `a, b`, overlap 0.0 |
| Summary quality | cosine **0.7169** (token cosine (fallback)) |
| Code quality | BLEU-4 **0.0945** |
| Readability (recovered) | 8 lines, 1 comment, 17 identifiers, avg length 6.29, unknown symbols 0 |
| Question answering | asked 1, evaluated 0 → 0.0% until you press ✅/❌ on the answer |
| Efficiency | 1 function(s), 0.42 s automated vs. 30 min assumed manual |
| Report | `storage/reports/<session>-evaluation.md` is written |

### History & Settings

History lists the session you just created; **Open this session** re-selects it
(toast: *Session opened: …*). Settings → **Test LLM connection** is expected to
report offline mode while no API key is configured.

---

## 3. What may legitimately differ from this sheet

- Timings (`0.42 s`, speed-up factor) and the session id are per run.
- Holdout examples are a rotating sample; the counts (20/20, 10/10) are stable.
- With `GHIDRA_HOME` configured the engine card changes to `ghidra-headless` and the
  analysis duration is real rather than 0 s; the 48/48 probe result and 100% match stay the same.
- With an LLM key set, summaries/code names/answers come from the model (e.g. a
  different `recovered_name`), so BLEU, cosine and name similarity shift; the probe
  result is still the correctness signal.
- Probe CSVs/JSON downloads carry the run's session id in the filename.

## 4. Fastest demo order

1. Start the mock API: `python mock_api/server.py`.
2. Upload `billing.elf` → **Validate & create session** → **Run analysis now**.
3. Reconstruction → **Reconstruct selected** (`calc`) → Summaries → **Generate / refresh all summaries**.
4. Probe & testing → **Run comparison** (expect 48/48).
5. AI refinement → run once (expect baseline 48/48, 0 iterations).
6. Black-box API testing → **Probe the API** for `/api/refund`, then `/api/price`.
7. Ask AI → suggested question → Evaluation → **Evaluate this session**.
