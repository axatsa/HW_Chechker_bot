from utils.html_format import chunk_html_text, format_safe_html


def test_format_escapes_text_but_preserves_allowed_tags():
    assert format_safe_html("<b>ok</b> <script> &") == "<b>ok</b> &lt;script&gt; &amp;"


def test_format_closes_unbalanced_tags():
    assert format_safe_html("<b>text") == "<b>text</b>"


def test_chunking_keeps_tags_balanced_and_under_limit():
    chunks = chunk_html_text("<b>word</b> " * 120, max_len=400)
    assert len(chunks) > 1
    assert all(len(chunk) <= 400 for chunk in chunks)
    assert all(chunk.count("<b>") == chunk.count("</b>") for chunk in chunks)
