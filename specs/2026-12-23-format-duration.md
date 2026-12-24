# Spec: Human-readable duration formatting   |   Spec ID: SPEC-2026-12-23-format-duration   |   Status: draft
Supersedes: none

## Problem & why
Durations are measured in milliseconds, but a raw number such as `125430.7` is hard
for a person to read quickly. The project needs a small, pure, dependency-free
formatter that turns a millisecond count into a short, readable text ("850 ms",
"12.3 s", "2 m 05 s"). Today no such helper exists. A single function with a fixed,
explicit contract lets later work use one consistent format without each caller
inventing its own rounding and unit rules.

## Goals / Non-goals
- Goal: a pure function `format_duration(ms)` exposed by a new top-level module
  `durations` (at the repository root), using the Python standard library only.
- Goal: deterministic output across three bands (milliseconds, seconds, minutes),
  with the unit chosen after rounding.
- Goal: clear rejection of invalid input (negative, non-finite, non-numeric).
- Non-goal: localisation or any language other than the English unit symbols below.
- Non-goal: parsing text back into a duration.
- Non-goal: using the function anywhere, including the console output. No existing
  file changes.
- Non-goal: an hours unit or any unit larger than minutes.
- Non-goal: configurable precision, units, or separators.

## User stories
- US-1: As a person reading a report, I want a short duration with a sensible unit,
  so that I understand the time at a glance.
- US-2: As a developer, I want the unit boundaries to follow the rounded value, so
  that I never see confusing text such as "1000 ms" or "60.0 s".
- US-3: As a developer, I want invalid input to fail loudly, so that bad data is not
  silently rendered as a plausible duration.

## Acceptance criteria (EARS)
Definitions used below:
- "rounded to N" means rounding half away from zero (half-up for non-negative
  values) on the numeric value received, applied once per step, from the original
  input (never from an already rounded value).
- The separator between number and unit, and between parts, is a single ASCII
  space (U+0020). The output contains no leading or trailing whitespace.

Formatting:
- AC-1: The system shall expose a function `format_duration(ms)` from a module
  named `durations` at the repository root, which returns a `str` and has no side
  effects (no I/O, no global state change), using the Python standard library only.
  _(observable: `from durations import format_duration` works in a clean
  environment without third-party packages; repeated calls with the same input
  return equal strings)_
- AC-2: WHEN the input rounded to a whole millisecond is less than 1000, the system
  shall return that whole number followed by " ms".
  _(observable: 850 -> "850 ms"; 0 -> "0 ms"; 849.6 -> "850 ms"; 999.4 -> "999 ms";
  0.4 -> "0 ms"; 0.5 -> "1 ms")_
- AC-3: WHEN the input rounded to a whole millisecond is at least 1000 AND the input
  rounded to tenths of a second is less than 60.0, the system shall return the
  seconds with exactly one decimal digit followed by " s".
  _(observable: 1000 -> "1.0 s"; 12300 -> "12.3 s"; 12340 -> "12.3 s";
  12350 -> "12.4 s"; 59949 -> "59.9 s"; 999.6 -> "1.0 s"; 999.5 -> "1.0 s")_
- AC-4: WHEN the input rounded to tenths of a second is at least 60.0, the system
  shall round the input to whole seconds and return the whole minutes, then " m ",
  then the remaining seconds as exactly two digits, then " s".
  _(observable: 60000 -> "1 m 00 s"; 59960 -> "1 m 00 s"; 125000 -> "2 m 05 s";
  125430.7 -> "2 m 05 s"; 119500 -> "2 m 00 s"; 3599000 -> "59 m 59 s")_
- AC-5: The system shall never produce an hours unit; minutes shall grow without an
  upper bound and without zero-padding.
  _(observable: 3600000 -> "60 m 00 s"; 36000000 -> "600 m 00 s")_
- AC-6: The system shall accept both `int` and `float` inputs and produce the same
  text for numerically equal values.
  _(observable: 1500 and 1500.0 both -> "1.5 s"; 60000 and 60000.0 both ->
  "1 m 00 s")_
- AC-7: WHEN the input is negative zero (`-0.0`), the system shall treat it as zero.
  _(observable: -0.0 -> "0 ms")_

Invalid input:
- AC-8: IF the input is less than zero, THEN the system shall raise `ValueError`,
  checked on the original value before any rounding.
  _(observable: -1 -> ValueError; -0.4 -> ValueError (not "0 ms"); -60000 ->
  ValueError)_
- AC-9: IF the input is a float NaN or infinity, THEN the system shall raise
  `ValueError`.
  _(observable: float("nan"), float("inf") -> ValueError; float("-inf") ->
  ValueError)_
- AC-10: IF the input is not an `int` or `float` (including `bool`, `str`, `None`,
  and other numeric types such as `Decimal`), THEN the system shall raise
  `TypeError`.
  _(observable: "850", None, True, Decimal("1") -> TypeError)_
- AC-11: WHEN the system raises `ValueError` or `TypeError`, the error message shall
  name the rejected value or its type.
  _(observable: the exception's string contains the repr of the value (ValueError)
  or the type name (TypeError))_

## Edge cases
- Exactly 0 -> "0 ms" → AC-2
- Sub-millisecond positive floats (0.4, 0.5) -> "0 ms" / "1 ms" → AC-2
- 999.5 / 999.6 cross into seconds after rounding -> "1.0 s" → AC-3
- 59950..59999 cross into minutes after rounding -> "1 m 00 s" → AC-4
- Whole-second rounding in the minute band carries into the next minute
  (119500 -> "2 m 00 s") → AC-4
- One hour and beyond stays in minutes → AC-5
- `int` vs equal `float` → AC-6
- Negative zero → AC-7
- Small negative that would round to zero (-0.4) → AC-8
- NaN / infinity → AC-9
- `bool` (a subclass of `int` in Python) → AC-10
- Strings, `None`, `Decimal`, `Fraction` → AC-10
- Very large finite values (e.g. 1e15) -> very large minute count → AC-5;
  accepted: no special handling beyond that.
- Binary float representation making a value land a hair below a half point
  (e.g. a value displayed as x.x5 that is stored slightly below it) → accepted: the
  rounding follows the stored float value, per the definition above.
- Subclasses of `int`/`float` other than `bool` (e.g. `IntEnum` members) →
  accepted: treated as their numeric value, no special handling.

## Non-functional
- Purity: no I/O, no logging, no dependence on locale, time zone, or environment;
  the decimal separator is always "." (AC-1).
- Dependencies: Python standard library only (AC-1).
- Performance: a single call shall complete in under 50 microseconds on a typical
  developer machine (constant time, no loops over the input magnitude).
- Security / a11y: not applicable (no external input path, no UI).

## Cross-module interactions
None. The new module is standalone, imports nothing outside the standard library,
and is not called by any existing module in this change (console integration is a
non-goal). Failure contract to future callers: `ValueError` for negative or
non-finite numbers, `TypeError` for non-`int`/`float` input (AC-8..AC-10).

## Contracts
`format_duration(ms) -> str`
- `ms` (input, required): `int` or `float`, finite, `>= 0` (`-0.0` allowed),
  in milliseconds. `bool` is not accepted.
- Return: one of three text shapes (ASCII, single spaces, no padding at the ends):
  - `"<N> ms"` — N is an integer 0..999, no leading zeros.
  - `"<S>.<d> s"` — S is an integer 1..59, d a single digit.
  - `"<M> m <SS> s"` — M an integer >= 1 without padding, SS two digits 00..59.
- Errors: `ValueError` (negative, NaN, infinity); `TypeError` (any other type).

## Untrusted inputs
none. The function receives a number from in-process callers; it reads no
third-party text.

## Open questions
None blocking. Defaults chosen where the request was silent: half-up rounding (not
Python's banker's rounding), `TypeError` for non-numeric and `bool` input,
`ValueError` for NaN/infinity, `-0.0` accepted as zero.
