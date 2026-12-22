"""LLM-клиент: OpenAI-совместимый API / Ollama / Mock + structured output (A-0)."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Iterator

from pydantic import BaseModel, ValidationError

try:  # необязательная зависимость: .env подхватывается, если установлен python-dotenv
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - окружение без python-dotenv
    pass


class LLMError(RuntimeError):
    """Базовая ошибка LLM-слоя."""


class StructuredOutputError(LLMError):
    """LLM не вернул валидный JSON по схеме после всех попыток."""


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)


def extract_json_candidates(text: str) -> Iterator[Any]:
    """Достаёт JSON-кандидаты из ответа модели: fenced-блоки, затем «сырые» объекты."""
    if not isinstance(text, str):
        return
    decoder = json.JSONDecoder()
    seen: set[str] = set()
    for m in _FENCE_RE.finditer(text):
        chunk = m.group(1).strip()
        if chunk and chunk not in seen:
            seen.add(chunk)
            try:
                yield decoder.raw_decode(chunk)[0]
                continue
            except ValueError:
                pass
        for i, ch in enumerate(chunk):
            if ch == "{":
                try:
                    yield decoder.raw_decode(chunk[i:])[0]
                    break
                except ValueError:
                    continue
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                yield decoder.raw_decode(text[i:])[0]
            except ValueError:
                continue


def _default_model(provider: str) -> str:
    if provider == "ollama":
        return os.getenv("LLM_MODEL") or "qwen2.5:7b-instruct"
    return os.getenv("LLM_MODEL") or "gpt-4o-mini"


class LLMClient:
    """Провайдер LLM через OpenAI-совместимый API (OpenAI/OpenRouter/Ollama)."""

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float | None = None,
        temperature: float = 0.2,
        max_retries: int = 2,
    ) -> None:
        self.provider = (provider or os.getenv("LLM_PROVIDER") or "mock").strip().lower()
        self.model = model or _default_model(self.provider)
        default_base = "http://localhost:11434/v1" if self.provider == "ollama" else None
        self.base_url = base_url or os.getenv("LLM_BASE_URL") or default_base
        default_key = "ollama" if self.provider == "ollama" else ""
        self.api_key = api_key or os.getenv("LLM_API_KEY") or default_key
        self.timeout = float(timeout if timeout is not None else os.getenv("LLM_TIMEOUT", "60"))
        self.temperature = temperature
        self.max_retries = int(max_retries)
        self.last_usage: dict[str, Any] = {}

    def _make_client(self) -> Any:
        try:
            from openai import OpenAI
        except Exception as exc:  # pragma: no cover - зависит от окружения
            raise LLMError(
                "Пакет openai не установлен. Установите зависимости из requirements.txt "
                "или используйте LLM_PROVIDER=mock."
            ) from exc
        kwargs: dict[str, Any] = {"api_key": self.api_key or "not-needed", "timeout": self.timeout}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        return OpenAI(**kwargs)

    def _chat_raw(self, messages: list[dict[str, str]], temperature: float | None = None) -> str:
        client = self._make_client()
        resp = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature if temperature is None else temperature,
        )
        usage = getattr(resp, "usage", None)
        if usage is not None:
            self.last_usage = {
                "prompt_tokens": getattr(usage, "prompt_tokens", None),
                "completion_tokens": getattr(usage, "completion_tokens", None),
                "total_tokens": getattr(usage, "total_tokens", None),
            }
        return resp.choices[0].message.content or ""

    def chat(self, messages: list[dict[str, str]], temperature: float | None = None) -> str:
        return self._chat_raw(messages, temperature=temperature)

    @staticmethod
    def _parse_structured(raw: Any, schema: type[BaseModel]) -> BaseModel:
        if isinstance(raw, schema):
            return raw
        if isinstance(raw, BaseModel):
            return schema.model_validate(raw.model_dump())
        text = raw if isinstance(raw, str) else str(raw)
        errors: list[str] = []
        for obj in extract_json_candidates(text):
            try:
                return schema.model_validate(obj)
            except ValidationError as exc:
                errors.append(str(exc).splitlines()[0])
        detail = "; ".join(errors[:2]) or (text[:200] if text else "пустой ответ")
        raise StructuredOutputError(f"Нет валидного JSON для {schema.__name__}: {detail}")

    def generate_structured(
        self,
        prompt: str,
        schema: type[BaseModel],
        system: str | None = None,
        retries: int | None = None,
        temperature: float | None = None,
    ) -> BaseModel:
        """Запрос к LLM со строгим JSON-выводом и ретраями при ошибке валидации."""
        attempts = self.max_retries if retries is None else int(retries)
        schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        sys_prompt = (system or "Ты — ассистент фитнес-приложения gym-ai.") + (
            "\n\nВерни ТОЛЬКО валидный JSON-объект без пояснений, соответствующий JSON-схеме:\n"
            + schema_json
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": prompt},
        ]
        last_error: Exception | None = None
        for _ in range(attempts + 1):
            raw = self.chat(messages, temperature=temperature)
            try:
                return self._parse_structured(raw, schema)
            except (StructuredOutputError, ValidationError) as exc:
                last_error = exc
                raw_text = raw if isinstance(raw, str) else str(raw)
                messages.append({"role": "assistant", "content": raw_text[:4000]})
                messages.append(
                    {
                        "role": "user",
                        "content": f"Ответ не прошёл валидацию ({exc}). Исправь и верни только JSON.",
                    }
                )
        raise StructuredOutputError(
            f"Не удалось получить валидный {schema.__name__} за {attempts + 1} попыток: {last_error}"
        )


class MockLLM:
    """Детерминированная заглушка для тестов и демо без ключей.

    Для structured-вызовов возвращает JSON-черновик, вложенный в промпт (fenced или
    сырой объект), провалидированный схемой. Для chat — фиксированный ответ.
    """

    provider = "mock"
    model = "mock"

    def __init__(self, canned_chat: str | None = None) -> None:
        self.canned_chat = canned_chat
        self.calls: list[dict[str, Any]] = []

    def chat(self, messages: list[dict[str, str]], temperature: float | None = None) -> str:
        self.calls.append({"type": "chat", "messages": list(messages), "temperature": temperature})
        if self.canned_chat is not None:
            return self.canned_chat
        return "Демо-режим: ответ без обращения к внешней LLM."

    def generate_structured(
        self,
        prompt: str,
        schema: type[BaseModel],
        system: str | None = None,
        retries: int = 2,
        temperature: float | None = None,
    ) -> BaseModel:
        self.calls.append({"type": "structured", "schema": schema.__name__})
        for obj in extract_json_candidates(prompt):
            try:
                return schema.model_validate(obj)
            except ValidationError:
                continue
        raise StructuredOutputError(f"MockLLM: в промпте нет валидного JSON для {schema.__name__}")


def build_llm(provider: str | None = None, **kwargs: Any) -> LLMClient | MockLLM:
    """Собирает LLM-клиент по LLM_PROVIDER (по умолчанию mock)."""
    prov = (provider or os.getenv("LLM_PROVIDER") or "mock").strip().lower()
    if prov == "mock":
        return MockLLM()
    return LLMClient(provider=prov, **kwargs)
