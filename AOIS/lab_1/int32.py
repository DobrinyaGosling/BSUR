from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from bit_vector import BitVector
from constants import MAGNITUDE_BITS, SIGN_BIT_INDEX, WORD_BITS


INT32_MIN: int = -(2**31)
INT32_MAX: int = 2**31 - 1


def _require_int32_range(value: int) -> None:
    if value < INT32_MIN or value > INT32_MAX:
        raise OverflowError("Value does not fit into signed 32-bit range.")


def _split_sign_magnitude(value: int) -> Tuple[int, int]:
    sign = 1 if value < 0 else 0
    magnitude = -value if value < 0 else value
    return sign, magnitude


@dataclass(frozen=True)
class TwosComplementInt32:
    bits: BitVector

    @classmethod
    def from_decimal(cls, value: int) -> "TwosComplementInt32":
        _require_int32_range(value)
        if value >= 0:
            return cls(BitVector.from_unsigned_int(value, WORD_BITS))
        magnitude = BitVector.from_unsigned_int(-value, WORD_BITS)
        inverted = magnitude.invert()
        plus_one = BitVector.from_unsigned_int(1, WORD_BITS)
        result, _ = inverted.add_unsigned(plus_one)
        return cls(result)

    def to_decimal(self) -> int:
        if self.bits.bit(SIGN_BIT_INDEX) == 0:
            return self.bits.to_unsigned_int()
        inverted = self.bits.invert()
        plus_one = BitVector.from_unsigned_int(1, WORD_BITS)
        magnitude, _ = inverted.add_unsigned(plus_one)
        return -magnitude.to_unsigned_int()

    def add(self, other: "TwosComplementInt32") -> Tuple["TwosComplementInt32", bool]:
        result_bits, _ = self.bits.add_unsigned(other.bits)
        overflow = self._overflow_after_add(other, result_bits)
        return TwosComplementInt32(result_bits), overflow

    def negate(self) -> "TwosComplementInt32":
        inverted = self.bits.invert()
        plus_one = BitVector.from_unsigned_int(1, WORD_BITS)
        negated, _ = inverted.add_unsigned(plus_one)
        return TwosComplementInt32(negated)

    def to_sign_magnitude_bits(self) -> BitVector:
        value = self.to_decimal()
        sign, magnitude = _split_sign_magnitude(value)
        magnitude_bits = BitVector.from_unsigned_int(magnitude, MAGNITUDE_BITS)
        return BitVector.from_bits([sign] + magnitude_bits.as_list())

    def to_ones_complement_bits(self) -> BitVector:
        value = self.to_decimal()
        if value >= 0:
            return BitVector.from_unsigned_int(value, WORD_BITS)
        positive_bits = BitVector.from_unsigned_int(-value, WORD_BITS)
        return positive_bits.invert()

    def _overflow_after_add(self, other: "TwosComplementInt32", result: BitVector) -> bool:
        left_sign = self.bits.bit(SIGN_BIT_INDEX)
        right_sign = other.bits.bit(SIGN_BIT_INDEX)
        result_sign = result.bit(SIGN_BIT_INDEX)
        same_sign = left_sign == right_sign
        return bool(same_sign and result_sign != left_sign)


@dataclass(frozen=True)
class SignMagnitudeInt32:
    bits: BitVector

    @classmethod
    def from_decimal(cls, value: int) -> "SignMagnitudeInt32":
        _require_int32_range(value)
        sign, magnitude = _split_sign_magnitude(value)
        magnitude_bits = BitVector.from_unsigned_int(magnitude, MAGNITUDE_BITS)
        full_bits = BitVector.from_bits([sign] + magnitude_bits.as_list())
        return cls(full_bits)

    def sign_bit(self) -> int:
        return self.bits.bit(SIGN_BIT_INDEX)

    def magnitude_bits(self) -> BitVector:
        return self.bits.slice(1, WORD_BITS)

    def to_decimal(self) -> int:
        magnitude = self.magnitude_bits().to_unsigned_int()
        return -magnitude if self.sign_bit() == 1 else magnitude


def multiply_sign_magnitude(
    left: SignMagnitudeInt32, right: SignMagnitudeInt32
) -> Tuple[SignMagnitudeInt32, bool]:
    result_sign = left.sign_bit() ^ right.sign_bit()
    left_mag = BitVector.from_bits([0] + left.magnitude_bits().as_list())
    right_mag = BitVector.from_bits([0] + right.magnitude_bits().as_list())
    product, overflow = _multiply_unsigned_word(left_mag, right_mag)
    result_bits = BitVector.from_bits([result_sign] + list(product.bits[1:]))
    return SignMagnitudeInt32(result_bits), overflow


def divide_sign_magnitude_scaled(
    dividend: SignMagnitudeInt32, divisor: SignMagnitudeInt32, scale: int
) -> Tuple[SignMagnitudeInt32, bool, bool]:
    if divisor.magnitude_bits().to_unsigned_int() == 0:
        return SignMagnitudeInt32.from_decimal(0), False, True
    result_sign = dividend.sign_bit() ^ divisor.sign_bit()
    scaled_dividend, overflow = _multiply_by_small(
        BitVector.from_bits([0] + dividend.magnitude_bits().as_list()), scale
    )
    if overflow:
        return SignMagnitudeInt32.from_decimal(0), True, False
    quotient, _ = _divide_unsigned_word(
        scaled_dividend, BitVector.from_bits([0] + divisor.magnitude_bits().as_list())
    )
    result_bits = BitVector.from_bits([result_sign] + list(quotient.bits[1:]))
    return SignMagnitudeInt32(result_bits), False, False


def _multiply_unsigned_word(left: BitVector, right: BitVector) -> Tuple[BitVector, bool]:
    if left.length != WORD_BITS or right.length != WORD_BITS:
        raise ValueError("Expected 32-bit operands.")
    result = BitVector.zeros(WORD_BITS)
    overflow = False
    for shift in range(WORD_BITS - 1, -1, -1):
        if right.bit(shift) == 0:
            continue
        addend, dropped = _shift_left_with_drops(left, WORD_BITS - 1 - shift)
        result, carry = result.add_unsigned(addend)
        overflow = overflow or dropped or carry == 1
    return result, overflow


def _shift_left_with_drops(value: BitVector, count: int) -> Tuple[BitVector, bool]:
    if value.length != WORD_BITS:
        raise ValueError("Expected 32-bit value.")
    if count == 0:
        return value, False
    if count >= WORD_BITS:
        dropped_any = any(bit == 1 for bit in value.bits)
        return BitVector.zeros(WORD_BITS), dropped_any
    dropped = any(bit == 1 for bit in value.bits[:count])
    shifted = value.shift_left(count)
    return shifted, dropped


def _divide_unsigned_word(dividend: BitVector, divisor: BitVector) -> Tuple[BitVector, BitVector]:
    if dividend.length != WORD_BITS or divisor.length != WORD_BITS:
        raise ValueError("Expected 32-bit operands.")
    if divisor.to_unsigned_int() == 0:
        raise ZeroDivisionError("division by zero")
    quotient_bits = [0] * WORD_BITS
    remainder = BitVector.zeros(WORD_BITS)
    for index in range(WORD_BITS):
        remainder = remainder.shift_left(1).with_bit(WORD_BITS - 1, dividend.bit(index))
        remainder, quotient_bits[index] = _try_subtract(remainder, divisor)
    return BitVector.from_bits(quotient_bits), remainder


def _try_subtract(remainder: BitVector, divisor: BitVector) -> Tuple[BitVector, int]:
    if remainder.compare_unsigned(divisor) < 0:
        return remainder, 0
    new_remainder, _ = remainder.subtract_unsigned(divisor)
    return new_remainder, 1


def _multiply_by_small(value: BitVector, factor: int) -> Tuple[BitVector, bool]:
    if value.length != WORD_BITS:
        raise ValueError("Expected 32-bit value.")
    if factor < 0:
        raise ValueError("factor must be non-negative.")
    if factor == 0:
        return BitVector.zeros(WORD_BITS), False
    if factor == 1:
        return value, False
    return _multiply_by_repeated_add(value, factor)


def _multiply_by_repeated_add(value: BitVector, factor: int) -> Tuple[BitVector, bool]:
    result = BitVector.zeros(WORD_BITS)
    overflow = False
    addend = value
    remaining = factor
    while remaining > 0:
        if remaining % 2 == 1:
            result, carry = result.add_unsigned(addend)
            overflow = overflow or carry == 1
        remaining //= 2
        if remaining == 0:
            break
        addend, dropped = _shift_left_with_drops(addend, 1)
        overflow = overflow or dropped
    return result, overflow
