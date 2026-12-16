import html
import re
from typing import List

ALLOWED_HTML_TAG_PATTERN = re.compile(r"&lt;(/?)(b|i|code|u|s)&gt;", re.IGNORECASE)
HTML_TAG_PATTERN = re.compile(r"<(/?)(b|i|code|u|s)>", re.IGNORECASE)


def _balance_html_tags(text: str) -> str:
    """Закрывает незакрытые теги и удаляет лишние закрывающие теги."""
    result: List[str] = []
    stack: List[str] = []
    pos = 0

    for match in HTML_TAG_PATTERN.finditer(text):
        result.append(text[pos : match.start()])
        is_closing = bool(match.group(1))
        tag = match.group(2).lower()

        if not is_closing:
            stack.append(tag)
            result.append(f"<{tag}>")
        elif tag in stack:
            while stack:
                top = stack.pop()
                result.append(f"</{top}>")
                if top == tag:
                    break
        pos = match.end()

    result.append(text[pos:])
    while stack:
        result.append(f"</{stack.pop()}>")
    return "".join(result)


def format_safe_html(text: str) -> str:
    """Экранирует спецсимволы HTML, сохраняя безопасные парные теги Telegram."""
    escaped = html.escape(text, quote=False)
    restored = ALLOWED_HTML_TAG_PATTERN.sub(
        lambda m: f"<{m.group(1)}{m.group(2).lower()}>",
        escaped,
    )
    return _balance_html_tags(restored)


def _safe_split_index(text: str, candidate: int) -> int:
    """Сдвигает точку разреза, чтобы не разорвать HTML-тег <...> или сущность &...;."""
    last_lt = text.rfind("<", 0, candidate)
    last_gt = text.rfind(">", 0, candidate)
    if last_lt > last_gt:
        candidate = last_lt

    last_amp = text.rfind("&", 0, candidate)
    last_semi = text.rfind(";", 0, candidate)
    if last_amp > last_semi and (candidate - last_amp) <= 10:
        candidate = last_amp

    return candidate


def _apply_tags(stack: List[str], text: str) -> List[str]:
    updated = list(stack)
    for match in HTML_TAG_PATTERN.finditer(text):
        closing = bool(match.group(1))
        tag = match.group(2).lower()
        if not closing:
            updated.append(tag)
        elif tag in updated:
            while updated:
                if updated.pop() == tag:
                    break
    return updated


def chunk_html_text(text: str, max_len: int = 4000) -> List[str]:
    """Split HTML while carrying tag state without duplicating markup between chunks."""
    if max_len < 256:
        raise ValueError("max_len must be at least 256 characters")
    if len(text) <= max_len:
        return [text]

    chunks: List[str] = []
    remaining = text
    stack: List[str] = []
    while remaining:
        prefix = "".join(f"<{tag}>" for tag in stack)
        closing_reserve = 4 * len(stack) + 8
        budget = max_len - len(prefix) - closing_reserve
        if budget <= 0:
            raise ValueError("HTML nesting is too deep to fit within max_len")
        if len(remaining) <= budget:
            split_at = len(remaining)
        else:
            split_at = remaining.rfind("\n\n", 0, budget)
            if split_at <= 0:
                split_at = remaining.rfind("\n", 0, budget)
            if split_at <= 0:
                split_at = remaining.rfind(" ", 0, budget)
            if split_at <= 0:
                split_at = budget
            split_at = _safe_split_index(remaining, split_at)
            if split_at <= 0:
                boundaries = [
                    index + 1 for index in (remaining.find(">"), remaining.find(";"))
                    if index >= 0
                ]
                split_at = min(boundaries) if boundaries else budget

        while split_at > 0:
            raw_chunk = remaining[:split_at]
            next_stack = _apply_tags(stack, raw_chunk)
            suffix = "".join(f"</{tag}>" for tag in reversed(next_stack))
            if len(prefix) + len(raw_chunk) + len(suffix) <= max_len:
                break
            split_at = _safe_split_index(remaining, max(1, split_at - 32))
        if split_at <= 0:
            raise ValueError("Unable to split HTML safely within max_len")

        raw_chunk = remaining[:split_at]
        tail = remaining[split_at:]
        next_stack = _apply_tags(stack, raw_chunk)
        suffix = "".join(f"</{tag}>" for tag in reversed(next_stack))
        chunks.append(prefix + raw_chunk + suffix)
        stack = next_stack
        remaining = tail

    return chunks
