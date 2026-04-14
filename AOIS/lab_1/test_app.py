# test_main.py
import pytest
from unittest.mock import patch, MagicMock, call
from io import StringIO
import sys

# Импортируем тестируемый модуль
from main import ConsoleApp, MenuItem, main


# ==================== Тесты базовых классов ====================

def test_menu_item_creation():
    """Тест создания MenuItem"""
    handler = lambda: None
    item = MenuItem(title="Test", handler=handler)
    assert item.title == "Test"
    assert item.handler == handler
    # frozen dataclass - нельзя изменить


def test_console_app_init():
    """Тест инициализации ConsoleApp"""
    app = ConsoleApp()
    assert app._running is True
    assert isinstance(app._menu, dict)
    assert "0" in app._menu
    assert "1" in app._menu
    assert len(app._menu) == 8  # 7 задач + выход


def test_console_app_exit():
    """Тест выхода из приложения"""
    app = ConsoleApp()
    app._exit()
    assert app._running is False


# ==================== Тесты вспомогательных методов ====================

@pytest.mark.parametrize("scaled_value,scale,expected", [
    (123456, 100000, "1.23456"),
    (-123456, 100000, "-1.23456"),
    (50000, 100000, "0.50000"),
    (0, 100000, "0.00000"),
    (1000000, 100000, "10.00000"),
    (-1, 100000, "-0.00001"),
])
def test_format_scaled_decimal(scaled_value, scale, expected):
    """Тест форматирования масштабированного десятичного числа"""
    app = ConsoleApp()
    result = app._format_scaled_decimal(scaled_value, scale)
    assert result == expected


@patch('main.Float32')
def test_apply_float_op_add(mock_float):
    """Тест применения операции сложения"""
    app = ConsoleApp()
    left = MagicMock()
    right = MagicMock()
    expected = MagicMock()

    left.add.return_value = expected

    result = app._apply_float_op("+", left, right)

    left.add.assert_called_once_with(right)
    assert result == expected


@patch('main.Float32')
def test_apply_float_op_subtract(mock_float):
    """Тест применения операции вычитания"""
    app = ConsoleApp()
    left = MagicMock()
    right = MagicMock()
    expected = MagicMock()

    left.subtract.return_value = expected

    result = app._apply_float_op("-", left, right)

    left.subtract.assert_called_once_with(right)
    assert result == expected


@patch('main.Float32')
def test_apply_float_op_multiply(mock_float):
    """Тест применения операции умножения"""
    app = ConsoleApp()
    left = MagicMock()
    right = MagicMock()
    expected = MagicMock()

    left.multiply.return_value = expected

    result = app._apply_float_op("*", left, right)

    left.multiply.assert_called_once_with(right)
    assert result == expected


@patch('main.Float32')
def test_apply_float_op_divide(mock_float):
    """Тест применения операции деления"""
    app = ConsoleApp()
    left = MagicMock()
    right = MagicMock()
    expected = MagicMock()

    left.divide.return_value = expected

    result = app._apply_float_op("/", left, right)

    left.divide.assert_called_once_with(right)
    assert result == expected


def test_apply_float_op_invalid():
    """Тест невалидной операции"""
    app = ConsoleApp()
    left = MagicMock()
    right = MagicMock()

    with pytest.raises(ValueError, match="Операция должна быть"):
        app._apply_float_op("%", left, right)


@patch('main.codec_gray')
def test_read_bcd_codec_valid(mock_codec_gray):
    """Тест чтения валидного кодека BCD"""
    app = ConsoleApp()
    mock_codec = MagicMock()
    mock_codec_gray.return_value = mock_codec

    with patch('builtins.input', return_value='e'):
        result = app._read_bcd_codec()

    mock_codec_gray.assert_called_once()
    assert result == mock_codec


def test_read_bcd_codec_invalid():
    """Тест чтения невалидного кодека BCD"""
    app = ConsoleApp()

    with patch('builtins.input', return_value='x'):
        with pytest.raises(ValueError, match="Вариант должен быть"):
            app._read_bcd_codec()


@pytest.mark.parametrize("input_val,expected", [
    ("42", 42),
    ("-100", -100),
    ("0", 0),
    ("2147483647", 2147483647),  # INT32_MAX
    ("-2147483648", -2147483648),  # INT32_MIN
])
def test_read_int_valid(input_val, expected):
    """Тест чтения валидного целого числа"""
    app = ConsoleApp()

    with patch('builtins.input', return_value=input_val):
        result = app._read_int("Prompt: ")

    assert result == expected


def test_read_int_invalid():
    """Тест чтения невалидного целого числа"""
    app = ConsoleApp()

    with patch('builtins.input', return_value='abc'):
        with pytest.raises(ValueError):
            app._read_int("Prompt: ")


def test_print_bits(capsys):
    """Тест вывода битов"""
    from main import format_bits
    app = ConsoleApp()

    # Мокаем format_bits чтобы он просто возвращал строку
    with patch('main.format_bits', return_value='1010 1100'):
        app._print_bits("Test", [1, 0, 1, 0, 1, 1, 0, 0])

    captured = capsys.readouterr()
    assert "Test: 1010 1100" in captured.out


def test_print_bcd(capsys):
    """Тест вывода BCD"""
    app = ConsoleApp()

    # Создаём моки для битовых групп
    mock_bv1 = MagicMock()
    mock_bv1.bits = (1, 0, 1, 0)
    mock_bv2 = MagicMock()
    mock_bv2.bits = (0, 1, 0, 1)

    with patch('main.format_bits', side_effect=['1010', '0101']):
        app._print_bcd("BCD Test", [mock_bv1, mock_bv2])

    captured = capsys.readouterr()
    assert "BCD Test: 1010 0101" in captured.out


# ==================== Тесты обработчиков задач ====================

@patch('main.TwosComplementInt32')
@patch('main.format_bits')
def test_task_1_convert_codes(mock_format, mock_tc, capsys):
    """Тест задачи 1: конвертация кодов"""
    app = ConsoleApp()

    # Настраиваем моки
    mock_instance = MagicMock()
    mock_instance.to_sign_magnitude_bits.return_value = MagicMock(bits=(0,) * 32)
    mock_instance.to_ones_complement_bits.return_value = MagicMock(bits=(0,) * 32)
    mock_instance.bits = MagicMock(bits=(0,) * 32)
    mock_tc.from_decimal.return_value = mock_instance
    mock_format.return_value = '0000 0000'

    with patch('builtins.input', side_effect=['42']):
        app._task_1_convert_codes()

    captured = capsys.readouterr()
    assert "Десятичное: 42" in captured.out
    assert "Прямой код" in captured.out
    assert "Обратный код" in captured.out
    assert "Доп. код" in captured.out
    mock_tc.from_decimal.assert_called_with(42)


@patch('main.TwosComplementInt32')
@patch('main.format_bits')
def test_task_2_add_twos(mock_format, mock_tc, capsys):
    """Тест задачи 2: сложение в доп. коде"""
    app = ConsoleApp()

    # Создаём мок для результата сложения
    mock_result = MagicMock()
    mock_result.to_decimal.return_value = 15
    mock_result.bits = MagicMock(bits=(0,) * 32)

    # Настраиваем mock_tc.from_decimal().add() → (result, overflow)
    mock_instance = MagicMock()
    mock_instance.add.return_value = (mock_result, False)
    mock_instance.bits = MagicMock(bits=(0,) * 32)
    mock_tc.from_decimal.return_value = mock_instance

    mock_format.return_value = '0000 1111'

    with patch('builtins.input', side_effect=['10', '5']):
        app._task_2_add_twos()

    captured = capsys.readouterr()
    assert "A+B (10): 15" in captured.out
    assert "Переполнение: НЕТ" in captured.out


@patch('main.TwosComplementInt32')
@patch('main.format_bits')
def test_task_3_sub_twos(mock_format, mock_tc, capsys):
    """Тест задачи 3: вычитание в доп. коде"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_result = MagicMock()
    mock_result.to_decimal.return_value = 15
    mock_result.bits = MagicMock(bits=(0,) * 32)

    mock_format.return_value = '0000 0101'

    with patch('builtins.input', side_effect=['10', '5']):
        app._task_3_sub_twos()

    captured = capsys.readouterr()
    assert "A-B (10): 5" in captured.out
    assert "-B (2, доп. код)" in captured.out


@patch('main.SignMagnitudeInt32')
@patch('main.multiply_sign_magnitude')
@patch('main.format_bits')
def test_task_4_mul_sign_magnitude(mock_format, mock_mul, mock_sm, capsys):
    """Тест задачи 4: умножение в прямом коде"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_instance.to_decimal.return_value = -20
    mock_instance.bits = MagicMock(bits=(0,) * 32)
    mock_sm.from_decimal.return_value = mock_instance

    mock_mul.return_value = (mock_instance, False)
    mock_format.return_value = '0001 0100'

    with patch('builtins.input', side_effect=['10', '-2']):
        app._task_4_mul_sign_magnitude()

    captured = capsys.readouterr()
    assert "A*B (10): -20" in captured.out
    assert "Переполнение: НЕТ" in captured.out


@patch('main.SignMagnitudeInt32')
@patch('main.divide_sign_magnitude_scaled')
@patch('main.format_bits')
def test_task_5_div_success(mock_format, mock_div, mock_sm, capsys):
    """Тест задачи 5: успешное деление"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_instance.to_decimal.return_value = 500000  # 5.00000 * 100000
    mock_instance.bits = MagicMock(bits=(0,) * 32)
    mock_sm.from_decimal.return_value = mock_instance

    mock_div.return_value = (mock_instance, False, False)
    mock_format.return_value = '0111 1010'

    with patch('builtins.input', side_effect=['10', '2']):
        app._task_5_div_sign_magnitude()

    captured = capsys.readouterr()
    assert "A/B (10, точность 5 знаков): 5.00000" in captured.out


@patch('main.SignMagnitudeInt32')
@patch('main.divide_sign_magnitude_scaled')
def test_task_5_div_zero(mock_div, mock_sm, capsys):
    """Тест задачи 5: деление на ноль"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_sm.from_decimal.return_value = mock_instance
    mock_div.return_value = (MagicMock(), False, True)  # div_zero = True

    with patch('builtins.input', side_effect=['10', '0']):
        app._task_5_div_sign_magnitude()

    captured = capsys.readouterr()
    assert "Деление на ноль" in captured.out


@patch('main.SignMagnitudeInt32')
@patch('main.divide_sign_magnitude_scaled')
def test_task_5_div_overflow(mock_div, mock_sm, capsys):
    """Тест задачи 5: переполнение при масштабировании"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_sm.from_decimal.return_value = mock_instance
    mock_div.return_value = (MagicMock(), True, False)  # overflow = True

    with patch('builtins.input', side_effect=['2147483647', '1']):
        app._task_5_div_sign_magnitude()

    captured = capsys.readouterr()
    assert "Переполнение при масштабировании" in captured.out


@patch('main.Float32')
@patch('main.format_bits')
def test_task_6_float32_ops(mock_format, mock_float, capsys):
    """Тест задачи 6: операции с Float32"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_instance.to_decimal_string.return_value = '4.0'
    mock_instance.bits = MagicMock(bits=(0,) * 32)
    mock_instance.add.return_value = mock_instance
    mock_float.from_decimal_string.return_value = mock_instance

    mock_format.return_value = '0100 0000'

    with patch('builtins.input', side_effect=['+', '1.5', '2.5']):
        app._task_6_float32_ops()

    captured = capsys.readouterr()
    assert "Результат (10): 4.0" in captured.out
    mock_float.from_decimal_string.assert_any_call('1.5')
    mock_float.from_decimal_string.assert_any_call('2.5')


@patch('main.Float32.from_decimal_string')
def test_task_6_float32_invalid_op(mock_from_str):
    """Тест невалидной операции — валидация в обработчике задачи"""
    app = ConsoleApp()

    with patch('builtins.input', side_effect=['%', '1.0', '2.0']):
        with pytest.raises(ValueError, match="Операция должна быть"):
            app._task_6_float32_ops()


@patch('main.BcdNumber')
@patch('main.codec_gray')
def test_task_7_bcd_add(mock_codec_gray, mock_bcd, capsys):
    """Тест задачи 7: сложение BCD"""
    app = ConsoleApp()

    mock_codec = MagicMock()
    mock_codec.name = "Gray"
    mock_codec_gray.return_value = mock_codec

    mock_result = MagicMock()
    mock_result.to_decimal_string.return_value = '22'
    mock_result.to_bit_groups.return_value = []

    mock_instance = MagicMock()
    mock_instance.to_decimal_string.return_value = '15'
    mock_instance.to_bit_groups.return_value = []
    mock_instance.add.return_value = mock_result

    mock_bcd.from_decimal_string.return_value = mock_instance

    with patch('builtins.input', side_effect=['e', '15', '7']):
        app._task_7_bcd_add()

    captured = capsys.readouterr()
    assert "Код: Gray" in captured.out
    assert "A+B (10): 22" in captured.out


# ==================== Тесты основного цикла run() ====================

@patch.object(ConsoleApp, '_print_menu')
@patch.object(ConsoleApp, '_exit')
def test_run_exit(mock_exit, mock_print_menu):
    """Тест быстрого выхода из приложения"""
    app = ConsoleApp()

    with patch('builtins.input', side_effect=['0', '0']):  # Второй '0' для остановки цикла
        mock_exit.side_effect = lambda: setattr(app, '_running', False)
        app.run()

    assert app._running is False


@patch.object(ConsoleApp, '_print_menu')
def test_run_invalid_choice(mock_print_menu, capsys):
    """Тест выбора несуществующего пункта меню"""
    app = ConsoleApp()

    with patch('builtins.input', side_effect=['99', '0']):
        app._running = False  # Сразу останавливаем после одного цикла
        app.run()

    captured = capsys.readouterr()
    assert "Неизвестный пункт" in captured.out


@patch.object(ConsoleApp, '_print_menu')
@patch.object(ConsoleApp, '_task_1_convert_codes')
def test_run_task_selection(mock_task1, mock_print_menu):
    """Тест выбора и выполнения задачи 1"""
    app = ConsoleApp()

    with patch('builtins.input', side_effect=['1', '0']):
        app._running = False
        app.run()

    mock_task1.assert_called_once()


# ==================== Тесты функции main() ====================

@patch('main.ConsoleApp')
def test_main_function(mock_console_app):
    """Тест функции main()"""
    mock_instance = MagicMock()
    mock_console_app.return_value = mock_instance

    from main import main
    main()

    mock_console_app.assert_called_once()
    mock_instance.run.assert_called_once()


# ==================== Тесты структуры меню ====================

def test_menu_keys_are_strings():
    """Тест что ключи меню - строки"""
    app = ConsoleApp()
    for key in app._menu:
        assert isinstance(key, str)


def test_menu_handlers_are_callable():
    """Тест что обработчики меню - вызываемые объекты"""
    app = ConsoleApp()
    for item in app._menu.values():
        assert callable(item.handler)


def test_menu_titles_are_strings():
    """Тест что заголовки меню - строки"""
    app = ConsoleApp()
    for item in app._menu.values():
        assert isinstance(item.title, str)


# ==================== Параметризованные тесты для всех операций Float32 ====================

@patch('main.Float32')
@pytest.mark.parametrize("operation", ["+", "-", "*", "/"])
def test_task_6_all_operations(mock_float, operation):
    """Тест всех операций Float32 параметризованно"""
    app = ConsoleApp()

    mock_instance = MagicMock()
    mock_instance.to_decimal_string.return_value = '4.0'
    mock_instance.bits = MagicMock(bits=(0,) * 32)

    # Настраиваем нужный метод в зависимости от операции
    if operation == '+':
        mock_instance.add.return_value = mock_instance
    elif operation == '-':
        mock_instance.subtract.return_value = mock_instance
    elif operation == '*':
        mock_instance.multiply.return_value = mock_instance
    else:  # '/'
        mock_instance.divide.return_value = mock_instance

    mock_float.from_decimal_string.return_value = mock_instance

    with patch('main.format_bits', return_value='0100'), \
            patch('builtins.input', side_effect=[operation, '2.0', '2.0']):
        app._task_6_float32_ops()


# ==================== Тесты обработки исключений в run() ====================

@patch.object(ConsoleApp, '_print_menu')
@patch.object(ConsoleApp, '_task_1_convert_codes')
def test_run_handler_exception(mock_task1, mock_print_menu, capsys):
    """Тест обработки исключения в обработчике"""
    app = ConsoleApp()
    mock_task1.side_effect = RuntimeError("Test error")

    with patch('builtins.input', side_effect=['1', '0']):
        app._running = False
        app.run()

    captured = capsys.readouterr()
    assert "Ошибка: Test error" in captured.out