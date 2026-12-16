from config import parse_gemini_tokens


def test_parse_gemini_tokens_strips_and_drops_empty_values():
    assert parse_gemini_tokens(" first, ,second ,, ") == ["first", "second"]


def test_parse_gemini_tokens_empty_input():
    assert parse_gemini_tokens(" , ") == []
