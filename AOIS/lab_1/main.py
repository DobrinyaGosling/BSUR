from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Sequence

from bcd import (
    BcdNumber,
    codec_gray,
)
from bit_vector import format_bits
from constants import BITS_GROUP_SIZE, DIVISION_SCALE
from float32_ieee754 import Float32
from int32 import (
    SignMagnitudeInt32,
    TwosComplementInt32,
    divide_sign_magnitude_scaled,
    multiply_sign_magnitude,
)
from bit_vector import BitVector


@dataclass(frozen=True)
class MenuItem:
    title: str
    handler: Callable[[], None]


class ConsoleApp:
    def __init__(self) -> None:
        self._menu: Dict[str, MenuItem] = {
            "1": MenuItem("Перевод 10 -> прямой/обратный/доп.", self._task_1_convert_codes),
            "2": MenuItem("Сложение (доп. код)", self._task_2_add_twos),
            "3": MenuItem("Вычитание (A + (-B), доп. код)", self._task_3_sub_twos),
            "4": MenuItem("Умножение (прямой код)", self._task_4_mul_sign_magnitude),
            "5": MenuItem("Деление (прямой код, точность 5 знаков)", self._task_5_div_sign_magnitude),
            "6": MenuItem("IEEE-754 float32 (+ - * /)", self._task_6_float32_ops),
            "7": MenuItem("Сложение BCD (Gray)", self._task_7_bcd_add),
            "0": MenuItem("Выход", self._exit),
        }
        self._running = True

    def run(self) -> None:
        while self._running:
            self._print_menu()
            choice = input("Выберите пункт: ").strip()
            item = self._menu.get(choice)
            if not item:
                print("Неизвестный пункт.\n")
                continue
            try:
                item.handler()
            except Exception as exc:
                print(f"Ошибка: {exc}\n")

    def _print_menu(self) -> None:
        print("Лабораторная работа 1: Представление чисел в памяти")
        for key in sorted(self._menu.keys()):
            print(f"{key}) {self._menu[key].title}")

    def _exit(self) -> None:
        self._running = False

    def _task_1_convert_codes(self) -> None:
        value = self._read_int("Введите целое число (int32): ")
        twos = TwosComplementInt32.from_decimal(value)
        direct = twos.to_sign_magnitude_bits()
        ones = twos.to_ones_complement_bits()
        print("\nДесятичное:", value)
        self._print_bits("Прямой код", direct.bits)
        self._print_bits("Обратный код", ones.bits)
        self._print_bits("Доп. код", twos.bits.bits)
        print()

    def _task_2_add_twos(self) -> None:
        left = self._read_int("A (int32): ")
        right = self._read_int("B (int32): ")
        left_tc = TwosComplementInt32.from_decimal(left)
        right_tc = TwosComplementInt32.from_decimal(right)
        result, overflow = left_tc.add(right_tc)
        print("\nA (10):", left, "A (2):", format_bits(left_tc.bits.bits, BITS_GROUP_SIZE))
        print("B (10):", right, "B (2):", format_bits(right_tc.bits.bits, BITS_GROUP_SIZE))
        print("A+B (10):", result.to_decimal())
        self._print_bits("A+B (2, доп. код)", result.bits.bits)
        print("Переполнение:", "ДА" if overflow else "НЕТ", "\n")

    def _task_3_sub_twos(self) -> None:
        minuend = self._read_int("A (уменьшаемое, int32): ")
        subtrahend = self._read_int("B (вычитаемое, int32): ")
        left = TwosComplementInt32.from_decimal(minuend)
        right = TwosComplementInt32.from_decimal(subtrahend).negate()
        result, overflow = left.add(right)
        print("\nA (10):", minuend)
        self._print_bits("A (2, доп. код)", left.bits.bits)
        print("B (10):", subtrahend)
        self._print_bits("-B (2, доп. код)", right.bits.bits)
        print("A-B (10):", result.to_decimal())
        self._print_bits("A-B (2, доп. код)", result.bits.bits)
        print("Переполнение:", "ДА" if overflow else "НЕТ", "\n")

    def _task_4_mul_sign_magnitude(self) -> None:
        left = self._read_int("A (int32): ")
        right = self._read_int("B (int32): ")
        left_sm = SignMagnitudeInt32.from_decimal(left)
        right_sm = SignMagnitudeInt32.from_decimal(right)
        product, overflow = multiply_sign_magnitude(left_sm, right_sm)
        print("\nA (10):", left)
        self._print_bits("A (2, прямой код)", left_sm.bits.bits)
        print("B (10):", right)
        self._print_bits("B (2, прямой код)", right_sm.bits.bits)
        print("A*B (10):", product.to_decimal())
        self._print_bits("A*B (2, прямой код)", product.bits.bits)
        print("Переполнение:", "ДА" if overflow else "НЕТ", "\n")

    def _task_5_div_sign_magnitude(self) -> None:
        dividend = self._read_int("A (делимое, int32): ")
        divisor = self._read_int("B (делитель, int32, не 0): ")
        left_sm = SignMagnitudeInt32.from_decimal(dividend)
        right_sm = SignMagnitudeInt32.from_decimal(divisor)
        quotient, overflow, div_zero = divide_sign_magnitude_scaled(left_sm, right_sm, DIVISION_SCALE)
        if div_zero:
            print("\nДеление на ноль.\n")
            return
        if overflow:
            print("\nПереполнение при масштабировании (A*10^5).\n")
            return
        decimal = self._format_scaled_decimal(quotient.to_decimal(), DIVISION_SCALE)
        print("\nA (10):", dividend)
        self._print_bits("A (2, прямой код)", left_sm.bits.bits)
        print("B (10):", divisor)
        self._print_bits("B (2, прямой код)", right_sm.bits.bits)
        print(f"A/B (10, точность 5 знаков): {decimal}")
        self._print_bits("A/B (2, прямой код, *10^5)", quotient.bits.bits)
        print()

    def _task_6_float32_ops(self) -> None:
        operation = input("Операция (+, -, *, /): ").strip()
        if operation not in {"+", "-", "*", "/"}:
            raise ValueError("Операция должна быть одной из: +, -, *, /.")
        left_text = input("A (десятичное, без e): ").strip()
        right_text = input("B (десятичное, без e): ").strip()
        left = Float32.from_decimal_string(left_text)
        right = Float32.from_decimal_string(right_text)
        result = self._apply_float_op(operation, left, right)
        print("\nA (10):", left.to_decimal_string())
        self._print_bits("A (2, float32)", left.bits.bits)
        print("B (10):", right.to_decimal_string())
        self._print_bits("B (2, float32)", right.bits.bits)
        print("Результат (10):", result.to_decimal_string())
        self._print_bits("Результат (2, float32)", result.bits.bits)
        print()

    def _task_7_bcd_add(self) -> None:
        codec = self._read_bcd_codec()
        left = input("A (целое неотрицательное): ").strip()
        right = input("B (целое неотрицательное): ").strip()
        left_bcd = BcdNumber.from_decimal_string(codec, left)
        right_bcd = BcdNumber.from_decimal_string(codec, right)
        result = left_bcd.add(right_bcd)
        print(f"\nКод: {codec.name}")
        print("A (10):", left_bcd.to_decimal_string())
        self._print_bcd("A (2, BCD)", left_bcd.to_bit_groups())
        print("B (10):", right_bcd.to_decimal_string())
        self._print_bcd("B (2, BCD)", right_bcd.to_bit_groups())
        print("A+B (10):", result.to_decimal_string())
        self._print_bcd("A+B (2, BCD)", result.to_bit_groups())
        print()

    def _read_int(self, prompt: str) -> int:
        text = input(prompt).strip()
        return int(text)

    def _print_bits(self, title: str, bits: Sequence[int]) -> None:
        print(f"{title}: {format_bits(bits, BITS_GROUP_SIZE)}")

    def _print_bcd(self, title: str, groups: List[BitVector]) -> None:
        joined = " ".join(format_bits(group.bits, 4, sep="") for group in groups)
        print(f"{title}: {joined}")

    def _format_scaled_decimal(self, scaled_value: int, scale: int) -> str:
        sign = "-" if scaled_value < 0 else ""
        absolute = -scaled_value if scaled_value < 0 else scaled_value
        integer_part = absolute // scale
        fraction = absolute % scale
        return f"{sign}{integer_part}.{fraction:05d}"

    def _apply_float_op(self, op: str, left: Float32, right: Float32) -> Float32:
        if op == "+":
            return left.add(right)
        if op == "-":
            return left.subtract(right)
        if op == "*":
            return left.multiply(right)
        return left.divide(right)

    def _read_bcd_codec(self):
        variants = {
            "e": codec_gray,
        }
        choice = input("Вариант (e=Gray): ").strip().lower()
        if choice not in variants:
            raise ValueError("Вариант должен быть: e.")
        return variants[choice]()


def main() -> None:
    ConsoleApp().run()


if __name__ == "__main__":
    main()
