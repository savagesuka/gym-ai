"""LLM-слой gym-ai: провайдеры, structured output, MockLLM (A-0)."""

from .client import (
    LLMClient,
    LLMError,
    MockLLM,
    StructuredOutputError,
    build_llm,
    extract_json_candidates,
)

__all__ = [
    "LLMClient",
    "LLMError",
    "MockLLM",
    "StructuredOutputError",
    "build_llm",
    "extract_json_candidates",
]
