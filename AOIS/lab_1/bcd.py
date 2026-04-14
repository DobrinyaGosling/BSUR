from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from bit_vector import BitVector


_DIGIT_BITS: int = 4


def _bits4(value: int) -> BitVector:
    return BitVector.from_unsigned_int(value, _DIGIT_BITS)


@dataclass(frozen=True)
class BcdCodec:
    name: str
    digit_to_bits: Dict[int, BitVector]
    bits_to_digit: Dict[Tuple[int, int, int, int], int]

    @classmethod
    def make(cls, name: str, mapping: Dict[int, int]) -> "BcdCodec":
        digit_to_bits = {digit: _bits4(code) for digit, code in mapping.items()}
        bits_to_digit = {tuple(bits.bits): digit for digit, bits in digit_to_bits.items()}
        return cls(name=name, digit_to_bits=digit_to_bits, bits_to_digit=bits_to_digit)

    def encode_digit(self, digit: int) -> BitVector:
        if digit not in self.digit_to_bits:
            raise ValueError("Digit must be in 0..9.")
        return self.digit_to_bits[digit]

    def decode_digit(self, bits: BitVector) -> int:
        key = tuple(bits.bits)
        if key not in self.bits_to_digit:
            raise ValueError(f"Invalid digit for {self.name}: {bits.bits}")
        return self.bits_to_digit[key]


def codec_8421() -> BcdCodec:
    mapping = {digit: digit for digit in range(10)}
    return BcdCodec.make("8421 BCD", mapping)


def codec_2421() -> BcdCodec:
    mapping = {
        0: 0b0000,
        1: 0b0001,
        2: 0b0010,
        3: 0b0011,
        4: 0b0100,
        5: 0b1011,
        6: 0b1100,
        7: 0b1101,
        8: 0b1110,
        9: 0b1111,
    }
    return BcdCodec.make("2421 BCD", mapping)


def codec_5421() -> BcdCodec:
    mapping = {
        0: 0b0000,
        1: 0b0001,
        2: 0b0010,
        3: 0b0011,
        4: 0b0100,
        5: 0b1000,
        6: 0b1001,
        7: 0b1010,
        8: 0b1011,
        9: 0b1100,
    }
    return BcdCodec.make("5421 BCD", mapping)


def codec_excess_3() -> BcdCodec:
    mapping = {digit: digit + 3 for digit in range(10)}
    return BcdCodec.make("Excess-3", mapping)


def codec_gray() -> BcdCodec:
    mapping = {digit: digit ^ (digit >> 1) for digit in range(10)}
    return BcdCodec.make("Gray BCD", mapping)


@dataclass(frozen=True)
class BcdNumber:
    codec: BcdCodec
    digits: Tuple[BitVector, ...]

    @classmethod
    def from_decimal_string(cls, codec: BcdCodec, text: str) -> "BcdNumber":
        cleaned = text.strip()
        if not cleaned or not cleaned.isdigit():
            raise ValueError("Only non-negative integers are supported for BCD.")
        digit_bits = [codec.encode_digit(int(ch)) for ch in cleaned]
        return cls(codec=codec, digits=tuple(digit_bits))

    def to_decimal_string(self) -> str:
        decoded = [str(self.codec.decode_digit(bits)) for bits in self.digits]
        return "".join(decoded).lstrip("0") or "0"

    def to_bit_groups(self) -> List[BitVector]:
        return list(self.digits)

    def add(self, other: "BcdNumber") -> "BcdNumber":
        if self.codec.name != other.codec.name:
            raise ValueError("BCD numbers must use the same codec.")
        adder = BcdAdder(self.codec)
        return adder.add(self, other)


class BcdAdder:
    def __init__(self, codec: BcdCodec) -> None:
        self._codec = codec

    def add(self, left: BcdNumber, right: BcdNumber) -> BcdNumber:
        left_digits = list(left.digits)
        right_digits = list(right.digits)
        self._pad_to_equal_length(left_digits, right_digits)
        if self._codec.name == "8421 BCD":
            result = self._add_8421(left_digits, right_digits)
            return BcdNumber(codec=self._codec, digits=tuple(result))
        result = self._add_by_decoding(left_digits, right_digits)
        return BcdNumber(codec=self._codec, digits=tuple(result))

    def _pad_to_equal_length(self, left: List[BitVector], right: List[BitVector]) -> None:
        padding_needed = max(len(left), len(right)) - min(len(left), len(right))
        if len(left) < len(right):
            left[:0] = [self._codec.encode_digit(0)] * padding_needed
            return
        right[:0] = [self._codec.encode_digit(0)] * padding_needed

    def _add_by_decoding(self, left: Sequence[BitVector], right: Sequence[BitVector]) -> List[BitVector]:
        carry = 0
        result: List[BitVector] = []
        for left_bits, right_bits in zip(reversed(left), reversed(right)):
            digit_sum = self._codec.decode_digit(left_bits) + self._codec.decode_digit(right_bits) + carry
            carry = 1 if digit_sum >= 10 else 0
            result.append(self._codec.encode_digit(digit_sum % 10))
        if carry == 1:
            result.append(self._codec.encode_digit(1))
        return list(reversed(result))

    def _add_8421(self, left: Sequence[BitVector], right: Sequence[BitVector]) -> List[BitVector]:
        carry = 0
        result: List[BitVector] = []
        for left_bits, right_bits in zip(reversed(left), reversed(right)):
            digit_value, carry = self._add_8421_digit(left_bits, right_bits, carry)
            result.append(_bits4(digit_value))
        if carry == 1:
            result.append(_bits4(1))
        return list(reversed(result))

    def _add_8421_digit(self, left: BitVector, right: BitVector, carry: int) -> Tuple[int, int]:
        raw_sum = left.to_unsigned_int() + right.to_unsigned_int() + carry
        digit_value = raw_sum % 16
        carry4 = 1 if raw_sum >= 16 else 0
        needs_correction = digit_value > 9 or carry4 == 1
        if not needs_correction:
            return digit_value, 0
        corrected = digit_value + 6
        carry_next = 1 if carry4 == 1 or corrected >= 16 else 0
        return corrected % 16, carry_next

