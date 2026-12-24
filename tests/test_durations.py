"""Tests for durations.format_duration (hermetic: no network, env or stand)."""
import ast
import re
import sys
from decimal import Decimal
from enum import IntEnum
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from durations import format_duration  # noqa: E402


@pytest.mark.parametrize("value, expected", [
    (850, "850 ms"),
    (0, "0 ms"),
    (849.6, "850 ms"),
    (999.4, "999 ms"),
    (0.4, "0 ms"),
    (0.5, "1 ms"),
])
def test_ms_band(value, expected):
    assert format_duration(value) == expected


@pytest.mark.parametrize("value, expected", [
    (1000, "1.0 s"),
    (12300, "12.3 s"),
    (12340, "12.3 s"),
    (12350, "12.4 s"),
    (59949, "59.9 s"),
    (999.6, "1.0 s"),
    (999.5, "1.0 s"),
])
def test_seconds_band(value, expected):
    assert format_duration(value) == expected


@pytest.mark.parametrize("value, expected", [
    (60000, "1 m 00 s"),
    (59960, "1 m 00 s"),
    (125000, "2 m 05 s"),
    (125430.7, "2 m 05 s"),
    (119500, "2 m 00 s"),
    (3599000, "59 m 59 s"),
])
def test_minutes_band(value, expected):
    assert format_duration(value) == expected


@pytest.mark.parametrize("value, expected", [
    (3600000, "60 m 00 s"),
    (36000000, "600 m 00 s"),
    (1e15, "16666666666 m 40 s"),
])
def test_no_hours_unit(value, expected):
    assert format_duration(value) == expected


@pytest.mark.parametrize("as_int", [1500, 60000, 999, 1000, 59950])
def test_int_float_equivalence(as_int):
    assert format_duration(as_int) == format_duration(float(as_int))


def test_negative_zero():
    assert format_duration(-0.0) == "0 ms"


@pytest.mark.parametrize("value", [-1, -0.4, -60000, -1e-9])
def test_negative_raises_value_error(value):
    with pytest.raises(ValueError) as exc:
        format_duration(value)
    assert repr(value) in str(exc.value)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_raises_value_error(value):
    with pytest.raises(ValueError) as exc:
        format_duration(value)
    assert repr(value) in str(exc.value)


@pytest.mark.parametrize("value", [
    "850", None, True, False, Decimal("1"), Fraction(1), [1],
])
def test_wrong_type_raises_type_error(value):
    with pytest.raises(TypeError) as exc:
        format_duration(value)
    assert type(value).__name__ in str(exc.value)


def test_intenum_accepted():
    class Ms(IntEnum):
        A = 850

    assert format_duration(Ms.A) == "850 ms"


_SWEEP = [0, 0.5, 999.49, 999.5, 1000, 59949.9, 59950, 60000, 3599499, 3599500]
_SHAPES = [
    re.compile(r"^\d{1,3} ms$"),
    re.compile(r"^[1-5]?\d\.\d s$"),
    re.compile(r"^[1-9]\d* m [0-5]\d s$"),
]


@pytest.mark.parametrize("value", _SWEEP)
def test_return_type_and_determinism(value):
    first = format_duration(value)
    assert isinstance(first, str)
    assert first == format_duration(value)
    assert first == first.strip()
    assert first.isascii()
    assert any(p.match(first) for p in _SHAPES), first


def test_stdlib_only():
    tree = ast.parse((ROOT / "durations.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add((node.module or "").split(".")[0])
    assert names
    # sys.stdlib_module_names exists on Python >= 3.10 (CI image is 3.12);
    # older local interpreters fall back to the modules this file may use.
    stdlib = getattr(sys, "stdlib_module_names", None) or {"math", "fractions"}
    assert names <= set(stdlib)


def test_no_print_or_io(capsys):
    for value in (0, 850, 12350, 125430.7, 1e15):
        format_duration(value)
    for bad in (-1, float("nan"), "x"):
        with pytest.raises((ValueError, TypeError)):
            format_duration(bad)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""
