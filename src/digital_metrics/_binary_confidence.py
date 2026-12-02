"""Exact ordering for binary confidence scores below binary64 range."""

import math
from decimal import Decimal
from functools import total_ordering
from numbers import Rational, Real

import numpy as np


def _compare_scaled(left: int, shift: int, right: int) -> int:
    """Compare two positive integers, with a binary exponent on the left."""
    bits = left.bit_length() + shift - right.bit_length()
    if bits:
        return 1 if bits > 0 else -1
    # Equal leading bits bound the shift by the operands' existing sizes.
    left <<= max(shift, 0)
    right <<= max(-shift, 0)
    return (left > right) - (left < right)


def _compare_decimal(mantissa: int, exponent: int, other: Decimal) -> int:
    """Compare a tiny positive dyadic with a positive finite Decimal."""
    _, digits, power = other.as_tuple()
    assert isinstance(power, int)
    if power >= 0:
        return -1
    coefficient = int(Decimal((0, digits, 0)))
    # m * 2**e versus c / 10**k becomes (m * 5**k) * 2**(e+k) versus c.
    # Bound 5**k by its leading bits so even trillion-place exponents stay compact.
    k = -power
    precision = max(64, coefficient.bit_length())
    while True:
        lower = upper = 1
        scale = exponent + k
        discarded = 0
        for bit in bin(k)[2:]:
            factor = 5 if bit == "1" else 1
            lower = lower * lower * factor
            upper = upper * upper * factor
            cut = max(0, upper.bit_length() - precision)
            lower >>= cut
            upper = -(-upper >> cut)
            discarded = 2 * discarded + cut
        scale += discarded
        low = _compare_scaled(mantissa * lower, scale, coefficient)
        if lower == upper:
            return low
        if low >= 0:
            return 1
        if _compare_scaled(mantissa * upper, scale, coefficient) <= 0:
            return -1
        precision *= 2


@total_ordering
class _TinyBinaryConfidence:
    """Compare a nonzero binary real below float64 range without expanding its exponent."""

    def __init__(self, value: Real, signed_mantissa: int, exponent: int) -> None:
        self.value = value
        self.mantissa = signed_mantissa
        self.exponent = exponent

    def __float__(self) -> float:
        return float(self.value)

    def _compare(self, other: object) -> int | None:
        left = self.mantissa
        shift = self.exponent
        if isinstance(other, _TinyBinaryConfidence):
            right = other.mantissa
            shift -= other.exponent
        elif isinstance(other, Decimal) and other.is_finite() and other:
            if (left < 0) != other.is_signed():
                return -1 if left < 0 else 1
            order = _compare_decimal(abs(left), shift, other.copy_abs())
            return -order if left < 0 else order
        elif isinstance(other, Rational):
            right = int(other.numerator)
            left *= int(other.denominator)
        elif isinstance(other, (float, np.floating, Decimal)):
            if not math.isfinite(other):
                return -1 if other > 0 else 1
            right, denominator = other.as_integer_ratio()
            left *= denominator
        else:
            return None
        if not right or (left < 0) != (right < 0):
            return -1 if left < 0 else 1
        order = _compare_scaled(abs(left), shift, abs(right))
        return -order if left < 0 else order

    def __lt__(self, other: object) -> bool:
        comparison = self._compare(other)
        return NotImplemented if comparison is None else comparison < 0

    def __eq__(self, other: object) -> bool:
        comparison = self._compare(other)
        return NotImplemented if comparison is None else comparison == 0
