from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from bit_vector import BitVector
from constants import (
    EXP_BITS,
    FLOAT32_EXP_BIAS,
    FLOAT32_EXP_MAX,
    MANTISSA_BITS,
    SIGN_BIT_INDEX,
    WORD_BITS,
)

_EXTRA_ROUND_BITS: int = 3
_SIGNIFICAND_BITS: int = MANTISSA_BITS + 1


def _parse_decimal_rational(text: str) -> Tuple[int, int, int]:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Empty number.")
    sign = 1 if cleaned.startswith("-") else 0
    number = cleaned[1:] if cleaned[0] in "+-" else cleaned
    if "e" in number.lower():
        raise ValueError("Scientific notation is not supported in this lab.")
    integer_part, fractional_part = _split_decimal_parts(number)
    numerator, denominator = _to_rational(integer_part, fractional_part)
    return sign, numerator, denominator


def _split_decimal_parts(number: str) -> Tuple[str, str]:
    if number.count(".") > 1:
        raise ValueError("Invalid decimal format.")
    if "." not in number:
        return number or "0", ""
    integer_part, fractional_part = number.split(".", 1)
    return integer_part or "0", fractional_part


def _to_rational(integer_part: str, fractional_part: str) -> Tuple[int, int]:
    if not integer_part.isdigit() or (fractional_part and not fractional_part.isdigit()):
        raise ValueError("Only digits and an optional dot are allowed.")
    digits = integer_part + fractional_part
    numerator = int(digits) if digits else 0
    denominator = 10 ** len(fractional_part)
    return numerator, denominator if denominator != 0 else 1


def _round_to_even(quotient: int, remainder: int, divisor: int) -> int:
    if remainder == 0:
        return quotient
    twice = remainder * 2
    if twice < divisor:
        return quotient
    if twice > divisor:
        return quotient + 1
    return quotient + (quotient & 1)


def _shift_right_round_to_even(value: int, shift: int) -> int:
    if shift <= 0:
        return value
    if shift >= value.bit_length() + 1:
        return 0
    shifted = value >> shift
    guard = (value >> (shift - 1)) & 1
    sticky_mask = (1 << (shift - 1)) - 1
    sticky = 1 if (value & sticky_mask) != 0 else 0
    if guard == 1 and (sticky == 1 or (shifted & 1) == 1):
        return shifted + 1
    return shifted


def _shift_right_with_sticky(value: int, shift: int) -> int:
    if shift <= 0:
        return value
    if shift >= value.bit_length() + 2:
        return 1 if value != 0 else 0
    dropped_mask = (1 << shift) - 1
    dropped = value & dropped_mask
    shifted = value >> shift
    return shifted | (1 if dropped != 0 else 0)


@dataclass(frozen=True)
class Float32:
    bits: BitVector

    @classmethod
    def zero(cls, sign: int = 0) -> "Float32":
        sign_bit = 1 if sign else 0
        return cls(BitVector.from_bits([sign_bit] + [0] * (WORD_BITS - 1)))

    @classmethod
    def from_decimal_string(cls, text: str) -> "Float32":
        sign, numerator, denominator = _parse_decimal_rational(text)
        if numerator == 0:
            return cls.zero(sign)
        return cls(_from_rational(sign, numerator, denominator))

    def to_decimal_string(self, fractional_digits: int = 8) -> str:
        sign, exponent, mantissa = _fields_from_bits(self.bits)
        if exponent == FLOAT32_EXP_MAX:
            return "-inf" if sign == 1 and mantissa == 0 else "inf"
        if exponent == 0 and mantissa == 0:
            return "-0" if sign == 1 else "0"
        numerator, denominator = _to_rational_from_fields(exponent, mantissa)
        value = _format_rational(numerator, denominator, fractional_digits)
        return "-" + value if sign == 1 and value != "0" else value

    def add(self, other: "Float32") -> "Float32":
        return _add_sub(self, other, subtract=False)

    def subtract(self, other: "Float32") -> "Float32":
        return _add_sub(self, other, subtract=True)

    def multiply(self, other: "Float32") -> "Float32":
        return _multiply(self, other)

    def divide(self, other: "Float32") -> "Float32":
        return _divide(self, other)


def _from_rational(sign: int, numerator: int, denominator: int) -> BitVector:
    exponent_unbiased, scaled_num, scaled_den = _normalize_rational(numerator, denominator)
    if exponent_unbiased > FLOAT32_EXP_BIAS:
        return _bits_from_fields(sign, FLOAT32_EXP_MAX, 0)
    if exponent_unbiased < -126:
        return _from_subnormal(sign, numerator, denominator)
    significand, exponent_unbiased = _significand_from_normalized(
        scaled_num, scaled_den, exponent_unbiased
    )
    if exponent_unbiased > FLOAT32_EXP_BIAS:
        return _bits_from_fields(sign, FLOAT32_EXP_MAX, 0)
    exponent_bits = exponent_unbiased + FLOAT32_EXP_BIAS
    mantissa = significand & ((1 << MANTISSA_BITS) - 1)
    return _bits_from_fields(sign, exponent_bits, mantissa)


def _normalize_rational(numerator: int, denominator: int) -> Tuple[int, int, int]:
    exponent = 0
    scaled_num = numerator
    scaled_den = denominator
    while scaled_num >= scaled_den * 2:
        scaled_den *= 2
        exponent += 1
    while scaled_num < scaled_den:
        scaled_num *= 2
        exponent -= 1
        if exponent < -200:
            break
    return exponent, scaled_num, scaled_den


def _significand_from_normalized(
    scaled_num: int, scaled_den: int, exponent_unbiased: int
) -> Tuple[int, int]:
    scale_bits = MANTISSA_BITS + 2
    dividend = scaled_num << scale_bits
    quotient, remainder = divmod(dividend, scaled_den)
    significand = quotient >> 2
    guard = (quotient >> 1) & 1
    round_bit = quotient & 1
    sticky = 1 if remainder != 0 else 0
    if guard == 1 and (round_bit == 1 or sticky == 1 or (significand & 1) == 1):
        significand += 1
    if significand == (1 << _SIGNIFICAND_BITS):
        significand >>= 1
        exponent_unbiased += 1
    return significand, exponent_unbiased


def _from_subnormal(sign: int, numerator: int, denominator: int) -> BitVector:
    scaled = numerator << (MANTISSA_BITS + 126)
    quotient, remainder = divmod(scaled, denominator)
    mantissa = _round_to_even(quotient, remainder, denominator)
    if mantissa == 0:
        return _bits_from_fields(sign, 0, 0)
    if mantissa >= (1 << MANTISSA_BITS):
        return _bits_from_fields(sign, 1, 0)
    return _bits_from_fields(sign, 0, mantissa)


def _bits_from_fields(sign: int, exponent: int, mantissa: int) -> BitVector:
    sign_bit = 1 if sign else 0
    exp_bits = BitVector.from_unsigned_int(exponent, EXP_BITS)
    mant_bits = BitVector.from_unsigned_int(mantissa, MANTISSA_BITS)
    return BitVector.from_bits([sign_bit] + exp_bits.as_list() + mant_bits.as_list())


def _fields_from_bits(bits: BitVector) -> Tuple[int, int, int]:
    sign = bits.bit(SIGN_BIT_INDEX)
    exponent_bits = bits.slice(1, 1 + EXP_BITS).to_unsigned_int()
    mantissa_bits = bits.slice(1 + EXP_BITS, WORD_BITS).to_unsigned_int()
    return sign, exponent_bits, mantissa_bits


def _to_rational_from_fields(exponent: int, mantissa: int) -> Tuple[int, int]:
    if exponent == 0:
        numerator = mantissa
        shift = 149
        return numerator, 1 << shift
    significand = (1 << MANTISSA_BITS) + mantissa
    exponent_unbiased = exponent - FLOAT32_EXP_BIAS
    power = exponent_unbiased - MANTISSA_BITS
    if power >= 0:
        return significand << power, 1
    return significand, 1 << (-power)


def _format_rational(numerator: int, denominator: int, fractional_digits: int) -> str:
    integer_part = numerator // denominator
    remainder = numerator % denominator
    digits = []
    for _ in range(max(0, fractional_digits)):
        remainder *= 10
        digit = remainder // denominator
        remainder = remainder % denominator
        digits.append(str(digit))
    if not digits:
        return str(integer_part)
    return f"{integer_part}.{''.join(digits)}".rstrip("0").rstrip(".")


def _unpack_to_components(value: Float32) -> Tuple[int, int, int]:
    sign, exponent, mantissa = _fields_from_bits(value.bits)
    if exponent == 0:
        return sign, -126, mantissa
    return sign, exponent - FLOAT32_EXP_BIAS, (1 << MANTISSA_BITS) | mantissa


def _pack_from_components(sign: int, exponent_unbiased: int, significand: int) -> Float32:
    if significand == 0:
        return Float32.zero(sign)
    if exponent_unbiased > FLOAT32_EXP_BIAS:
        return Float32(_bits_from_fields(sign, FLOAT32_EXP_MAX, 0))
    if exponent_unbiased < -126:
        shift = -126 - exponent_unbiased
        mantissa = _shift_right_round_to_even(significand, shift)
        mantissa &= (1 << MANTISSA_BITS) - 1
        return Float32(_bits_from_fields(sign, 0, mantissa))
    if exponent_unbiased == -126 and significand < (1 << MANTISSA_BITS):
        mantissa = significand
        return Float32(_bits_from_fields(sign, 0, mantissa))
    exponent_bits = exponent_unbiased + FLOAT32_EXP_BIAS
    mantissa = significand & ((1 << MANTISSA_BITS) - 1)
    return Float32(_bits_from_fields(sign, exponent_bits, mantissa))


def _add_sub(left: Float32, right: Float32, subtract: bool) -> Float32:
    left_sign, left_exp, left_sig = _unpack_to_components(left)
    right_sign, right_exp, right_sig = _unpack_to_components(right)
    if subtract:
        right_sign ^= 1
    if left_sig == 0:
        return _pack_from_components(right_sign, right_exp, right_sig)
    if right_sig == 0:
        return _pack_from_components(left_sign, left_exp, left_sig)
    return _add_sub_non_zero(left_sign, left_exp, left_sig, right_sign, right_exp, right_sig)


def _add_sub_non_zero(
    left_sign: int,
    left_exp: int,
    left_sig: int,
    right_sign: int,
    right_exp: int,
    right_sig: int,
) -> Float32:
    exp, left_ext, right_ext = _align_significands(left_exp, left_sig, right_exp, right_sig)
    combined_sig, result_sign = _combine_aligned(left_sign, left_ext, right_sign, right_ext)
    if combined_sig == 0:
        return Float32.zero(0)
    normalized_exp, normalized = _normalize_after_add(exp, combined_sig)
    rounded_sig, rounded_exp = _round_extended(normalized, normalized_exp)
    return _pack_from_components(result_sign, rounded_exp, rounded_sig)


def _align_significands(
    left_exp: int, left_sig: int, right_exp: int, right_sig: int
) -> Tuple[int, int, int]:
    left_ext = left_sig << _EXTRA_ROUND_BITS
    right_ext = right_sig << _EXTRA_ROUND_BITS
    if left_exp == right_exp:
        return left_exp, left_ext, right_ext
    if left_exp > right_exp:
        shifted = _shift_right_with_sticky(right_ext, left_exp - right_exp)
        return left_exp, left_ext, shifted
    shifted = _shift_right_with_sticky(left_ext, right_exp - left_exp)
    return right_exp, shifted, right_ext


def _combine_aligned(
    left_sign: int, left_ext: int, right_sign: int, right_ext: int
) -> Tuple[int, int]:
    if left_sign == right_sign:
        return left_ext + right_ext, left_sign
    if left_ext >= right_ext:
        return left_ext - right_ext, left_sign
    return right_ext - left_ext, right_sign


def _normalize_after_add(exponent: int, extended: int) -> Tuple[int, int]:
    if extended >= (1 << (_SIGNIFICAND_BITS + _EXTRA_ROUND_BITS + 1)):
        return exponent + 1, extended >> 1
    while exponent > -126 and extended < (1 << (_SIGNIFICAND_BITS + _EXTRA_ROUND_BITS - 1)):
        extended <<= 1
        exponent -= 1
    return exponent, extended


def _round_extended(extended: int, exponent: int) -> Tuple[int, int]:
    significand = extended >> _EXTRA_ROUND_BITS
    guard = (extended >> 2) & 1
    round_bit = (extended >> 1) & 1
    sticky = extended & 1
    if guard == 1 and (round_bit == 1 or sticky == 1 or (significand & 1) == 1):
        significand += 1
    if significand == (1 << _SIGNIFICAND_BITS):
        significand >>= 1
        exponent += 1
    return significand, exponent


def _multiply(left: Float32, right: Float32) -> Float32:
    left_sign, left_exp, left_sig = _unpack_to_components(left)
    right_sign, right_exp, right_sig = _unpack_to_components(right)
    if left_sig == 0 or right_sig == 0:
        return Float32.zero(left_sign ^ right_sign)
    sign = left_sign ^ right_sign
    exponent = left_exp + right_exp
    product = left_sig * right_sig
    if product >= (1 << (2 * _SIGNIFICAND_BITS - 1)):
        product >>= 1
        exponent += 1
    significand = _shift_right_round_to_even(product, MANTISSA_BITS)
    if significand == (1 << _SIGNIFICAND_BITS):
        significand >>= 1
        exponent += 1
    return _pack_from_components(sign, exponent, significand)


def _divide(left: Float32, right: Float32) -> Float32:
    left_sign, left_exp, left_sig = _unpack_to_components(left)
    right_sign, right_exp, right_sig = _unpack_to_components(right)
    sign = left_sign ^ right_sign
    if right_sig == 0:
        return Float32(_bits_from_fields(sign, FLOAT32_EXP_MAX, 0))
    if left_sig == 0:
        return Float32.zero(sign)
    exponent = left_exp - right_exp
    dividend = left_sig << (MANTISSA_BITS + _EXTRA_ROUND_BITS)
    quotient, remainder = divmod(dividend, right_sig)
    extended = quotient | (1 if remainder != 0 else 0)
    exponent, normalized = _normalize_after_div(exponent, extended)
    rounded_sig, rounded_exp = _round_extended(normalized, exponent)
    return _pack_from_components(sign, rounded_exp, rounded_sig)


def _normalize_after_div(exponent: int, extended: int) -> Tuple[int, int]:
    while extended >= (1 << (_SIGNIFICAND_BITS + _EXTRA_ROUND_BITS + 1)):
        extended >>= 1
        exponent += 1
    while exponent > -126 and extended < (1 << (_SIGNIFICAND_BITS + _EXTRA_ROUND_BITS - 1)):
        extended <<= 1
        exponent -= 1
    return exponent, extended

