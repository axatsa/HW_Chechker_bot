import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

EXCLUDED_MODEL_KEYWORDS = (
    "tts",
    "image",
    "imagen",
    "veo",
    "robotics",
    "computer-use",
    "embedding",
    "aqa",
    "audio",
    "live",
    "deep-research",
    "nano-banana",
)

FALLBACK_VISION_MODELS = [
    "models/gemini-2.5-flash",
    "models/gemini-2.0-flash",
    "models/gemini-1.5-flash",
]

SAFETY_FINISH_REASONS = {"SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}
RETRYABLE_ERRORS = {"quota_exceeded", "network_error", "empty_response", "api_error"}

ERROR_MESSAGES = {
    "quota_exceeded": "⏳ Лимиты API временно исчерпаны на всех ключах и моделях. Попробуйте через минуту.",
    "safety_blocked": "🛡 Запрос заблокирован фильтром безопасности модели. Попробуйте другое фото или формулировку.",
    "model_not_found": "⚠️ Доступные модели API не найдены или отклонили доступ. Проверьте ключи в .env.",
    "network_error": "🌐 Временная ошибка сети или сервиса Gemini. Попробуйте чуть позже.",
    "empty_response": "🤔 Не удалось распознать текст или получить ответ. Попробуйте сделать фото четче.",
    "api_error": "⚠️ Произошла ошибка при обращении к API. Попробуйте чуть позже.",
}


def score_gemini_model(name: str) -> Optional[int]:
    low_name = name.lower()
    if any(keyword in low_name for keyword in EXCLUDED_MODEL_KEYWORDS):
        return None
    if "flash" not in low_name and "pro" not in low_name:
        return None

    version_score = 0
    if "3.1" in low_name:
        version_score = 50
    elif re.search(r"(?:^|[-/])3(?:\.0)?(?:-|$)", low_name):
        version_score = 40
    elif "2.5" in low_name:
        version_score = 30
    elif "2.0" in low_name:
        version_score = 20
    elif "1.5" in low_name:
        version_score = 10

    tier_score = 20 if "flash" in low_name else 0
    lite_bonus = 5 if "lite" in low_name else 0
    stability_penalty = -2 if ("preview" in low_name or "exp" in low_name) else 0
    return version_score + tier_score + lite_bonus + stability_penalty


def score_gemma_model(name: str) -> int:
    low_name = name.lower()
    if "gemma-3" in low_name:
        score = 30
    elif "gemma-2" in low_name:
        score = 20
    else:
        score = 10
    if "27b" in low_name:
        score += 4
    elif "12b" in low_name:
        score += 3
    elif "4b" in low_name:
        score += 2
    elif "1b" in low_name:
        score += 1
    return score


def classify_genai_error(exc: Exception) -> str:
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if code == 429:
            return "quota_exceeded"
        if code in (403, 404):
            return "model_not_found"
        if code in (500, 502, 503, 504):
            return "network_error"

    err_str = str(exc).lower()
    if "429" in err_str or "quota" in err_str or "resource_exhausted" in err_str:
        return "quota_exceeded"
    if "404" in err_str or "not found" in err_str or "403" in err_str or "permission" in err_str:
        return "model_not_found"
    if "safety" in err_str or "blocked" in err_str:
        return "safety_blocked"
    if "timeout" in err_str or "connect" in err_str or "503" in err_str or "unavailable" in err_str:
        return "network_error"
    return "api_error"


def is_safety_blocked(response: Any) -> bool:
    prompt_feedback = getattr(response, "prompt_feedback", None)
    if prompt_feedback and getattr(prompt_feedback, "block_reason", None):
        return True
    candidates = getattr(response, "candidates", None) or []
    if candidates:
        finish_reason = str(getattr(candidates[0], "finish_reason", "") or "").upper()
        if any(reason in finish_reason for reason in SAFETY_FINISH_REASONS):
            return True
    return False


def build_model_request(
    model_name: str, contents: List[Any], prompt: str, response_schema: Optional[dict] = None
) -> Tuple[List[Any], Optional[genai_types.GenerateContentConfig]]:
    if "gemma" in model_name.lower():
        if contents and isinstance(contents[0], str):
            merged_contents = [f"{prompt}\n\n{contents[0]}", *contents[1:]]
        else:
            merged_contents = [prompt, *contents]
        return merged_contents, None

    options = {"system_instruction": prompt}
    if response_schema is not None:
        options.update(response_mime_type="application/json", response_schema=response_schema)
    return contents, genai_types.GenerateContentConfig(**options)


class GeminiService:
    """Управление пулом API-клиентов Gemini, поиском моделей и cooldown."""

    def __init__(
        self,
        tokens: Sequence[str],
        cooldown_seconds: float = 60.0,
        clients: Optional[Sequence[Any]] = None,
        clock: Callable[[], float] = time.monotonic,
        discover_on_init: bool = True,
    ):
        self.clients: List[Any] = (
            list(clients) if clients is not None else [genai.Client(api_key=t) for t in tokens]
        )
        if not self.clients:
            raise ValueError("At least one Gemini client/token is required.")

        self.cooldown_seconds = cooldown_seconds
        self.clock = clock
        self.current_token_index = 0
        self.cooldowns: Dict[Tuple[int, str], float] = {}
        self.token_status = ["unknown" for _ in self.clients]

        if discover_on_init:
            self.vision_models, self.text_models = self.discover_models()
        else:
            self.vision_models = list(FALLBACK_VISION_MODELS)
            self.text_models = []

    def discover_models(self) -> Tuple[List[str], List[str]]:
        for idx, client in enumerate(self.clients):
            try:
                models = list(client.models.list())
                self.token_status[idx] = "ok: model discovery succeeded"
                scored_vision: List[Tuple[str, int]] = []
                scored_gemma: List[Tuple[str, int]] = []

                for m in models:
                    actions = getattr(m, "supported_actions", None) or []
                    if "generateContent" not in actions:
                        continue

                    name = m.name
                    low_name = name.lower()

                    if "gemma" in low_name:
                        if not any(kw in low_name for kw in EXCLUDED_MODEL_KEYWORDS):
                            scored_gemma.append((name, score_gemma_model(name)))
                        continue

                    score = score_gemini_model(name)
                    if score is not None:
                        scored_vision.append((name, score))

                scored_vision.sort(key=lambda x: x[1], reverse=True)
                scored_gemma.sort(key=lambda x: x[1], reverse=True)

                vision_list = [f[0] for f in scored_vision] or list(FALLBACK_VISION_MODELS)
                gemma_list = [g[0] for g in scored_gemma]

                logging.info(
                    f"✨ Dynamic discovery (token {idx}): Found {len(vision_list)} vision models "
                    f"and {len(gemma_list)} text models."
                )
                logging.info(f"🏆 Top model: {vision_list[0]}")
                return vision_list, gemma_list
            except Exception as e:
                self.token_status[idx] = f"error: {classify_genai_error(e)}"
                logging.warning(f"⚠️ Discovery failed on token {idx}: {e}")

        logging.error("❌ Discovery failed on all tokens. Using fallback models.")
        return list(FALLBACK_VISION_MODELS), []

    async def generate_homework_response(
        self,
        contents: List[Any],
        prompt: str,
        has_images: bool,
        response_schema: Optional[dict] = None,
    ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Возвращает (reply_text, error_kind, model_used)."""
        models_to_try = list(self.vision_models)
        if not has_images:
            models_to_try.extend(self.text_models)

        num_tokens = len(self.clients)
        last_error_kind: Optional[str] = None

        for model_name in models_to_try:
            start_idx = self.current_token_index % num_tokens

            for offset in range(num_tokens):
                token_idx = (start_idx + offset) % num_tokens
                now = self.clock()
                cooldown_until = self.cooldowns.get((token_idx, model_name), 0.0)
                if now < cooldown_until:
                    last_error_kind = last_error_kind or "quota_exceeded"
                    continue

                client = self.clients[token_idx]
                request_contents, request_config = build_model_request(model_name, contents, prompt, response_schema)
                if response_schema is not None and "gemma" in model_name.lower():
                    continue

                try:
                    logging.info(f"🚀 Trying model {model_name} with token index {token_idx}")
                    response = await client.aio.models.generate_content(
                        model=model_name,
                        contents=request_contents,
                        config=request_config,
                    )

                    if is_safety_blocked(response):
                        self.token_status[token_idx] = "ok: request reached model"
                        logging.warning(f"🛡 Safety block from model {model_name} (token {token_idx})")
                        last_error_kind = "safety_blocked"
                        break

                    reply_text = (getattr(response, "text", None) or "").strip()
                    if not reply_text:
                        logging.warning(f"⚠️ Empty response from model {model_name} (token {token_idx})")
                        last_error_kind = "empty_response"
                        continue

                    self.current_token_index = token_idx
                    self.token_status[token_idx] = "ok: last request succeeded"
                    logging.info(f"✅ Success with model {model_name}")
                    return reply_text, None, model_name

                except Exception as exc:
                    error_kind = classify_genai_error(exc)
                    self.token_status[token_idx] = f"error: {error_kind}"
                    last_error_kind = error_kind
                    self.current_token_index = (token_idx + 1) % num_tokens

                    if error_kind == "quota_exceeded":
                        self.cooldowns[(token_idx, model_name)] = self.clock() + self.cooldown_seconds
                        logging.warning(
                            f"⚠️ Limit hit (429) for {model_name} on token {token_idx}. "
                            f"Cooldown {self.cooldown_seconds:.0f}s."
                        )
                        continue
                    if error_kind == "model_not_found":
                        logging.warning(f"❌ Model {model_name} unavailable/denied ({exc}). Skipping model...")
                        break

                    logging.error(f"❌ Error with {model_name} (token {token_idx}): {exc}")
                    continue

            logging.warning(f"⏭ Model {model_name} exhausted/failed across all tokens. Trying next model...")

        if response_schema is not None:
            # Some Gemini models/accounts do not support schema-constrained output.
            return await self.generate_homework_response(contents, prompt, has_images)
        return None, last_error_kind or "api_error", None
