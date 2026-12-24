# Implementation Plan: Human-readable duration formatting (`durations.format_duration`)

## Overview
Add a new standalone, pure, standard-library-only module `durations.py` at the repository root exposing
`format_duration(ms) -> str`, which renders a millisecond count as `"<N> ms"`, `"<S>.<d> s"` or
`"<M> m <SS> s"`, choosing the unit after half-up rounding and rejecting invalid input loudly.
Source: `specs/2026-12-23-format-duration.md` (SPEC-2026-12-23-format-duration). No existing file changes.

## Execution mode
single-agent (one pass) — specified by the caller; the work is one small module plus its tests, tightly coupled, so a lean linear sequence is used.

## Requirements (verified)
- R1 (AC-1): `from durations import format_duration` works from the repo root with no third-party packages; returns `str`; no I/O, no logging, no global state change; repeated calls with equal input return equal strings; decimal separator always `.` (locale-independent).
- R2 (AC-2): if `round_half_up(ms)` < 1000 → `"<int> ms"`. Examples: 850→"850 ms", 0→"0 ms", 849.6→"850 ms", 999.4→"999 ms", 0.4→"0 ms", 0.5→"1 ms".
- R3 (AC-3): if `round_half_up(ms)` >= 1000 and `round_half_up(ms/100)/10` < 60.0 → seconds with exactly one decimal + `" s"`. Examples: 1000→"1.0 s", 12300→"12.3 s", 12340→"12.3 s", 12350→"12.4 s", 59949→"59.9 s", 999.6→"1.0 s", 999.5→"1.0 s".
- R4 (AC-4): if tenths-of-seconds value >= 60.0 → round input to whole seconds (from the original input), output `"<M> m <SS> s"`. Examples: 60000→"1 m 00 s", 59960→"1 m 00 s", 125000→"2 m 05 s", 125430.7→"2 m 05 s", 119500→"2 m 00 s", 3599000→"59 m 59 s".
- R5 (AC-5): no hours unit; minutes unbounded, unpadded. 3600000→"60 m 00 s", 36000000→"600 m 00 s"; 1e15 accepted.
- R6 (AC-6): `int` and numerically equal `float` give identical text (1500/1500.0→"1.5 s"; 60000/60000.0→"1 m 00 s").
- R7 (AC-7): `-0.0` → "0 ms".
- R8 (AC-8): any input < 0 → `ValueError`, checked before rounding (-1, -0.4, -60000).
- R9 (AC-9): NaN, +inf, -inf → `ValueError`.
- R10 (AC-10): not `int`/`float` (incl. `bool`, `str`, `None`, `Decimal`, `Fraction`) → `TypeError`. Non-bool subclasses of int/float (e.g. `IntEnum`) are accepted.
- R11 (AC-11): `ValueError` message contains `repr(ms)`; `TypeError` message contains `type(ms).__name__`.
- R12 (Non-functional): one call < 50 µs on a typical dev machine; constant time (no loops over magnitude).
- R13 (Non-goal guard): no existing file is modified; the function is not wired into `console.py` or anywhere else.

## Open questions & recommendations
- Q: The spec header says `Status: draft`, while the request calls it approved. Proceed as approved? → default: yes, treat as approved; do not edit the spec.
- Q: Test location — a new `tests/test_durations.py` will be auto-collected by the CI step `python -m pytest tests -q` in `.github/workflows/eval-gate.yml`. Acceptable? → default: yes (adds a file, changes none; the tests are hermetic and fast).
- Q: Performance (R12) as an automated assertion would be flaky on shared CI runners. → default: verify with a one-off `timeit` command during implementation, not as a pytest assertion; the test suite only asserts constant-time structure indirectly (1e15 input returns promptly).
- Rec: Do the rounding with `fractions.Fraction` (exact rational from the stored float/int) and an explicit half-up formula `floor(x + Fraction(1, 2))` for x >= 0. This is exact, standard-library, constant time, and matches the spec definition "rounding follows the stored float value". Avoid built-in `round()` (banker's rounding: `round(0.5) == 0`), avoid `math.floor(ms + 0.5)` (float error, e.g. `0.49999999999999994 + 0.5 == 1.0`), and avoid `ms / 100` in float (introduces a second rounding error). `Decimal(ms)` division is also inexact under the default 28-digit context — `Fraction` sidesteps that.
- Rec: Check finiteness with `math.isfinite` only for `float` inputs: `math.isfinite(10**400)` raises `OverflowError` for huge ints. Ints are always finite.

## Affected modules & contracts
- `durations` (new root-level module, `durations.py`) — new pure function.
- `tests` — new test file `tests/test_durations.py`.
- Contracts: new public function `format_duration(ms: int | float) -> str` exactly as in the spec's Contracts section. No existing shared contract is changed.

## Architecture changes
- New file `durations.py` — standalone leaf module at the repo root (same level as `loader.py`, `console.py`); imports only `math` and `fractions` from the standard library; imported by nothing in this change. The repo is a flat Python script kit (no package layering, no onion/RSC boundary applies). The container mounts the repo at `/course/solutions/evals` (`docker-compose.yml`), so the root module is importable there with no Dockerfile change.

## Phased tasks

### Phase 1 — Module
- **T1**
  - **Action:** Create `durations.py` with a module docstring and `format_duration(ms)`:
    1. Type gate: `if type(ms) is bool or not isinstance(ms, (int, float)): raise TypeError(f"format_duration expects int or float milliseconds, got {type(ms).__name__}")`.
    2. Finite gate (floats only): `if isinstance(ms, float) and not math.isfinite(ms): raise ValueError(f"... got {ms!r}")`.
    3. Sign gate on the original value: `if ms < 0: raise ValueError(f"... got {ms!r}")` (`-0.0 < 0` is False, so `-0.0` passes — R7).
    4. `exact = Fraction(ms)` (exact; for `IntEnum` use `Fraction(int(ms))`/`Fraction(float(ms))` as appropriate, or simply `Fraction(ms)` which accepts int/float subclasses). Private helper `_round_half_up(x: Fraction) -> int` returning `math.floor(x + Fraction(1, 2))` (input is always >= 0).
    5. `whole_ms = _round_half_up(exact)`; if `whole_ms < 1000` → `f"{whole_ms} ms"`.
    6. `tenths = _round_half_up(exact / 100)`; if `tenths < 600` → `f"{tenths // 10}.{tenths % 10} s"` (integer formatting only — no float formatting, so locale and float repr cannot interfere).
    7. Else `secs = _round_half_up(exact / 1000)`; `m, s = divmod(secs, 60)`; return `f"{m} m {s:02d} s"`.
    No module-level mutable state, no printing/logging, no imports beyond `math` and `fractions`.
  - **Module:** `durations` (repo root)
  - **Type:** core
  - **Skills to use:** none (plain Python; the skill map's skills target TypeScript/React/SQL stacks)
  - **Owned paths:** `durations.py`
  - **Depends-on:** none
  - **Risk:** low
  - **Known gotchas:** built-in `round()` is banker's rounding (`round(0.5) == 0`, `round(12.35, 1)` float-dependent) — must not be used. `bool` is a subclass of `int` — reject with `type(ms) is bool` before the `isinstance` check. `math.isfinite` on a huge `int` raises `OverflowError` — call it only on floats. Every band threshold uses its own rounding from `exact` (the original input), never from `whole_ms` (spec definition "applied once per step, from the original input"). No `INSIGHTS.md` exists in this repo.
  - **Acceptance:** `python3 -I -c "import sys; sys.path.insert(0,'.'); from durations import format_duration as f; assert [f(850),f(999.5),f(59949),f(59950),f(119500),f(36000000),f(-0.0)]==['850 ms','1.0 s','59.9 s','1 m 00 s','2 m 00 s','600 m 00 s','0 ms']; print('ok')"` prints `ok`; `git status --porcelain` shows no modified tracked files.

### Phase 2 — Tests
- **T2**
  - **Action:** Create `tests/test_durations.py` (pytest, following `tests/test_steps.py` convention: `ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))`, then `from durations import format_duration`). Include:
    - `test_ms_band` — parametrized over every AC-2 example.
    - `test_seconds_band` — parametrized over every AC-3 example (incl. 999.5, 999.6).
    - `test_minutes_band` — parametrized over every AC-4 example (incl. 59960, 119500).
    - `test_no_hours_unit` — AC-5 examples plus `1e15` → `"16666666666 m 40 s"` (1e15 ms = 1e12 s = 16666666666 min 40 s).
    - `test_int_float_equivalence` — 1500/1500.0, 60000/60000.0 and the band boundaries 999/999.0, 1000/1000.0, 59950/59950.0.
    - `test_negative_zero` — `-0.0` → `"0 ms"`.
    - `test_negative_raises_value_error` — -1, -0.4, -60000, -1e-9; assert `repr(value)` in `str(exc)`.
    - `test_non_finite_raises_value_error` — nan, inf, -inf; assert `repr(value)` in message.
    - `test_wrong_type_raises_type_error` — `"850"`, `None`, `True`, `False`, `Decimal("1")`, `Fraction(1)`, `[1]`; assert `type(value).__name__` in message.
    - `test_intenum_accepted` — an `IntEnum` member with value 850 → `"850 ms"`.
    - `test_return_type_and_determinism` — result is `str`, two calls equal, no leading/trailing whitespace, only ASCII, matches one of the three contract regexes (`^\d{1,3} ms$`, `^[1-5]?\d\.\d s$`, `^[1-9]\d* m [0-5]\d s$`) over a sweep of representative values (0, 0.5, 999.49, 999.5, 1000, 59949.9, 59950, 60000, 3599499, 3599500).
    - `test_stdlib_only` — parse `durations.py` with `ast`, collect top-level names of all `import`/`from` statements, assert each is in `sys.stdlib_module_names`.
    - `test_no_print_or_io` — call with several inputs under `capsys`; assert captured stdout/stderr are empty.
  - **Module:** `tests`
  - **Type:** core
  - **Skills to use:** none
  - **Owned paths:** `tests/test_durations.py`
  - **Depends-on:** T1
  - **Risk:** low
  - **Known gotchas:** CI collects the whole `tests/` directory (`.github/workflows/eval-gate.yml` line 74) inside the Docker image with Python 3.12 and pytest 9.2.0 — keep the file hermetic (no network, no stand, no env vars, no new dependencies). `sys.stdlib_module_names` needs Python >= 3.10 (image is 3.12). Do not edit `tests/test_steps.py` or any other existing file.
  - **Acceptance:** `python3 -m pytest tests/test_durations.py -q` exits 0 with all tests passed (or, if pytest is not installed locally, `docker compose run --rm -T --entrypoint python eval -m pytest tests/test_durations.py -q` exits 0).

### Phase 3 — Verification
- **T3**
  - **Action:** Run the final checks; change nothing unless a check fails (then fix only within `durations.py` / `tests/test_durations.py`):
    1. Full suite as CI runs it: `docker compose run --rm -T --entrypoint python eval -m pytest tests -q` — new tests pass and the pass/fail status of pre-existing tests is unchanged versus `main` (pre-existing `test_steps.py` tests may be red by kit design; compare against a baseline run made before T1 if needed).
    2. Performance (R12): `python3 -I -c "import sys,timeit; sys.path.insert(0,'.'); from durations import format_duration as f; print(min(timeit.repeat(lambda: f(125430.7), number=10000, repeat=5))/10000*1e6, 'us')"` prints a value < 50.
    3. Scope (R13): `git status --porcelain` lists only `?? durations.py`, `?? tests/test_durations.py` and `?? docs/plans/format-duration.md` (plus pre-existing untracked `.claude/`, `specs/`); `git diff --stat` is empty.
  - **Module:** `durations`, `tests`
  - **Type:** core
  - **Skills to use:** none
  - **Owned paths:** none (read-only verification)
  - **Depends-on:** T2
  - **Risk:** low
  - **Known gotchas:** the Docker image builds on first run (~1 minute). The full-suite run does not need the stand or a model.
  - **Acceptance:** all three commands meet their stated results.

## Testing strategy
- Unit: `python3 -m pytest tests/test_durations.py -q` (local) or `docker compose run --rm -T --entrypoint python eval -m pytest tests/test_durations.py -q` (CI-equivalent image).
- Regression: `docker compose run --rm -T --entrypoint python eval -m pytest tests -q` (same command as the CI gate).
- Performance: one-off `timeit` command in T3 (not part of pytest, to avoid flaky CI).
- No integration or e2e tests: the module has no callers in this change.

## Risks & mitigations
- Half-up rounding implemented with float arithmetic or `round()` produces wrong boundary results (0.5, 999.5, 12350, 59950, 119500) → use exact `Fraction` arithmetic (T1) and parametrize every spec boundary example (T2).
- Bool slipping through as an int → explicit `type(ms) is bool` check plus `True`/`False` cases in T2.
- Huge ints causing `OverflowError` in the finiteness check → check finiteness only for floats; 1e15 and large-int behavior covered in T2.
- New test file affects the CI gate → tests are hermetic and stdlib-only; verified via the CI-equivalent command in T3.
- `Fraction` overhead vs the 50 µs budget → measured in T3; expected a few microseconds per call.

## Red-flags check
- [x] Every requirement maps to a task (R1–R11 → T1+T2; R12 → T3 step 2; R13 → T1 acceptance + T3 step 3)
- [x] No specification was authored or edited — requirements were taken as input
- [x] Execution mode is recorded and the plan is shaped for it (single-agent, linear T1 → T2 → T3)
- [x] Dependencies form a DAG (no cycles)
- [x] (multi-agent) Concurrent tasks have non-overlapping Owned paths — n/a, single-agent; paths are disjoint anyway
- [x] Every Acceptance is measurable
- [x] No edits to existing shared contracts without an explicit callout (none edited)
