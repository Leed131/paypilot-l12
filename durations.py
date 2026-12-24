"""Human-readable duration formatting.

Exposes ``format_duration(ms)``, which renders a millisecond count as
``"<N> ms"``, ``"<S>.<d> s"`` or ``"<M> m <SS> s"``. Pure, standard-library only.
"""

import math
from fractions import Fraction


def _round_half_up(x: Fraction) -> int:
    """Round a non-negative exact value half-up to an integer."""
    return math.floor(x + Fraction(1, 2))


def format_duration(ms):
    """Format ``ms`` (int or float milliseconds, finite, >= 0) as short text."""
    if type(ms) is bool or not isinstance(ms, (int, float)):
        raise TypeError(
            f"format_duration expects int or float milliseconds, got {type(ms).__name__}"
        )
    if isinstance(ms, float) and not math.isfinite(ms):
        raise ValueError(f"format_duration expects a finite value, got {ms!r}")
    if ms < 0:
        raise ValueError(f"format_duration expects a non-negative value, got {ms!r}")

    exact = Fraction(ms)

    whole_ms = _round_half_up(exact)
    if whole_ms < 1000:
        return f"{whole_ms} ms"

    tenths = _round_half_up(exact / 100)
    if tenths < 600:
        return f"{tenths // 10}.{tenths % 10} s"

    secs = _round_half_up(exact / 1000)
    minutes, seconds = divmod(secs, 60)
    return f"{minutes} m {seconds:02d} s"
