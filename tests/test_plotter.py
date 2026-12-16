import pytest

from services.plotter import parse_math_expression, render_plot


def test_parses_basic_function_and_returns_png():
    expr = parse_math_expression("x^2 - 4*x + 3")
    assert str(expr) == "x**2 - 4*x + 3"
    output = render_plot({"expressions": [{"expression": "x**2-4*x+3", "label": "f(x)"}], "x_min": -5, "x_max": 5})
    assert output.read(8) == b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize("source", ["__import__('os')", "x.__class__", "x + y", "x" * 200])
def test_rejects_unsafe_or_unsupported_expression(source):
    with pytest.raises((ValueError, SyntaxError, TypeError)):
        parse_math_expression(source)
