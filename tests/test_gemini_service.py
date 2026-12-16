from types import SimpleNamespace

import pytest

from services.gemini import GeminiService, build_model_request, classify_genai_error


def test_classifies_quota_error():
    assert classify_genai_error(RuntimeError("429 RESOURCE_EXHAUSTED")) == "quota_exceeded"


def test_structured_output_config_and_gemma_fallback():
    schema = {"type": "OBJECT", "properties": {"answer": {"type": "STRING"}}}
    _, config = build_model_request("models/gemini-2.5-flash", ["task"], "solve", schema)
    assert config.response_mime_type == "application/json"
    assert config.response_schema["type"] == "OBJECT"
    contents, gemma_config = build_model_request("models/gemma-3-4b", ["task"], "solve", schema)
    assert gemma_config is None
    assert contents[0].startswith("solve")


@pytest.mark.asyncio
async def test_rotates_after_quota_error_and_applies_cooldown():
    calls = []

    class Models:
        def __init__(self, token):
            self.token = token

        async def generate_content(self, **kwargs):
            calls.append(self.token)
            if self.token == "first":
                raise RuntimeError("429 quota exceeded")
            return SimpleNamespace(text="ok", candidates=[], prompt_feedback=None)

    def fake_client(token):
        return SimpleNamespace(aio=SimpleNamespace(models=Models(token)))

    now = [100.0]
    service = GeminiService(
        ["first", "second"],
        clients=[fake_client("first"), fake_client("second")],
        clock=lambda: now[0],
        cooldown_seconds=60,
        discover_on_init=False,
    )
    service.vision_models = ["models/test"]

    text, error, model = await service.generate_homework_response(["task"], "prompt", False)

    assert (text, error, model) == ("ok", None, "models/test")
    assert calls == ["first", "second"]
    assert service.cooldowns[(0, "models/test")] == 160.0
