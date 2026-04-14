from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple


Bit = int


def _validate_bit(value: int) -> Bit:
    if value not in (0, 1):
        raise ValueError("BitVector stores only 0/1 values.")
    return int(value)


@dataclass(frozen=True)
class BitVector:
    bits: Tuple[Bit, ...]

    @classmethod
    def zeros(cls, length: int) -> "BitVector":
        if length <= 0:
            raise ValueError("length must be positive.")
        return cls(tuple(0 for _ in range(length)))

    @classmethod
    def from_bits(cls, bits: Iterable[int]) -> "BitVector":
        validated = tuple(_validate_bit(bit) for bit in bits)
        if not validated:
            raise ValueError("BitVector cannot be empty.")
        return cls(validated)

    @classmethod
    def from_unsigned_int(cls, value: int, length: int) -> "BitVector":
        if length <= 0:
            raise ValueError("length must be positive.")
        if value < 0:
            raise ValueError("value must be non-negative.")
        result = [0] * length
        index = length - 1
        current = value
        while current > 0 and index >= 0:
            current, remainder = divmod(current, 2)
            result[index] = remainder
            index -= 1
        if current != 0:
            raise OverflowError("value does not fit into requested length.")
        return cls.from_bits(result)

    @property
    def length(self) -> int:
        return len(self.bits)

    def as_list(self) -> List[Bit]:
        return list(self.bits)

    def with_bit(self, index: int, value: int) -> "BitVector":
        new_bits = list(self.bits)
        new_bits[index] = _validate_bit(value)
        return BitVector.from_bits(new_bits)

    def bit(self, index: int) -> Bit:
        return self.bits[index]

    def invert(self) -> "BitVector":
        return BitVector.from_bits(1 - bit for bit in self.bits)

    def shift_left(self, count: int) -> "BitVector":
        if count < 0:
            raise ValueError("count must be non-negative.")
        if count == 0:
            return self
        if count >= self.length:
            return BitVector.zeros(self.length)
        return BitVector.from_bits(self.bits[count:] + (0,) * count)

    def shift_right(self, count: int) -> "BitVector":
        if count < 0:
            raise ValueError("count must be non-negative.")
        if count == 0:
            return self
        if count >= self.length:
            return BitVector.zeros(self.length)
        return BitVector.from_bits((0,) * count + self.bits[: self.length - count])

    def compare_unsigned(self, other: "BitVector") -> int:
        self._require_same_length(other)
        for left, right in zip(self.bits, other.bits):
            if left != right:
                return 1 if left > right else -1
        return 0

    def add_unsigned(self, other: "BitVector") -> Tuple["BitVector", Bit]:
        self._require_same_length(other)
        carry: Bit = 0
        result = [0] * self.length
        for index in range(self.length - 1, -1, -1):
            total = self.bits[index] + other.bits[index] + carry
            result[index] = total % 2
            carry = 1 if total >= 2 else 0
        return BitVector.from_bits(result), carry

    def subtract_unsigned(self, other: "BitVector") -> Tuple["BitVector", Bit]:
        self._require_same_length(other)
        borrow: Bit = 0
        result = [0] * self.length
        for index in range(self.length - 1, -1, -1):
            minuend = self.bits[index] - borrow
            subtrahend = other.bits[index]
            if minuend < subtrahend:
                minuend += 2
                borrow = 1
            else:
                borrow = 0
            result[index] = minuend - subtrahend
        return BitVector.from_bits(result), borrow

    def to_unsigned_int(self) -> int:
        value = 0
        for bit in self.bits:
            value = value * 2 + bit
        return value

    def slice(self, start: int, end: int) -> "BitVector":
        if start < 0 or end > self.length or start >= end:
            raise ValueError("Invalid slice bounds.")
        return BitVector.from_bits(self.bits[start:end])

    def concat(self, other: "BitVector") -> "BitVector":
        return BitVector.from_bits(self.bits + other.bits)

    def _require_same_length(self, other: "BitVector") -> None:
        if self.length != other.length:
            raise ValueError("BitVectors must have the same length.")


def format_bits(bits: Sequence[int], group: int = 4, sep: str = " ") -> str:
    if group <= 0:
        raise ValueError("group must be positive.")
    chunks = []
    for index in range(0, len(bits), group):
        chunk = "".join(str(_validate_bit(bit)) for bit in bits[index : index + group])
        chunks.append(chunk)
    return sep.join(chunks)

