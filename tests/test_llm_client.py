import pytest
from pydantic import BaseModel

from gym_ai.llm.client import (
    LLMClient,
    MockLLM,
    StructuredOutputError,
    build_llm,
    extract_json_candidates,
)


class Draft(BaseModel):
    x: int
    name: str


def test_mock_llm_returns_fenced_draft():
    llm = MockLLM()
    prompt = 'Инструкция\n```json\n{"x": 3, "name": "тест"}\n```\nконец'
    obj = llm.generate_structured(prompt, Draft)
    assert isinstance(obj, Draft)
    assert obj.x == 3 and obj.name == "тест"


def test_mock_llm_returns_raw_json_from_prompt():
    llm = MockLLM()
    prompt = 'Черновик: {"x": 1, "name": "raw"} — верни JSON.'
    obj = llm.generate_structured(prompt, Draft)
    assert obj.x == 1 and obj.name == "raw"


def test_mock_llm_raises_without_json():
    with pytest.raises(StructuredOutputError):
        MockLLM().generate_structured("нет json", Draft)


def test_extract_json_candidates_skips_broken_blocks():
    text = '```json\n{битый}\n```\nпотом {"x": 2, "name": "ok"}'
    found = [o for o in extract_json_candidates(text) if isinstance(o, dict) and "x" in o]
    assert found and found[0]["x"] == 2


def test_mock_llm_chat_is_deterministic():
    llm = MockLLM(canned_chat="Привет!")
    assert llm.chat([{"role": "user", "content": "hi"}]) == "Привет!"
    assert llm.provider == "mock"


class ScriptedLLM(LLMClient):
    def __init__(self, replies):
        super().__init__(provider="openai", model="test-model", api_key="test-key")
        self.replies = list(replies)
        self.calls = 0
        self.seen_messages = []

    def _chat_raw(self, messages, temperature=None):
        self.calls += 1
        self.seen_messages.append([dict(m) for m in messages])
        return self.replies.pop(0)


def test_structured_output_retries_after_invalid_json():
    llm = ScriptedLLM(["это не json", '```json\n{"x": 7, "name": "ok"}\n```'])
    obj = llm.generate_structured("собери Draft", Draft, retries=2)
    assert obj.x == 7 and obj.name == "ok"
    assert llm.calls == 2
    second = llm.seen_messages[1]
    assert any("не прошёл валидацию" in m["content"] for m in second if m["role"] == "user")


def test_structured_output_raises_after_retries():
    llm = ScriptedLLM(["bad", "bad", "bad"])
    with pytest.raises(StructuredOutputError):
        llm.generate_structured("собери Draft", Draft, retries=2)
    assert llm.calls == 3


def test_structured_output_system_prompt_contains_schema():
    llm = ScriptedLLM(['{"x": 1, "name": "a"}'])
    llm.generate_structured("промпт", Draft)
    system = llm.seen_messages[0][0]
    assert system["role"] == "system"
    assert "JSON-схеме" in system["content"]
    assert '"x"' in system["content"]


def test_build_llm_by_provider():
    assert isinstance(build_llm("mock"), MockLLM)
    client = build_llm("openai", api_key="k", model="m")
    assert isinstance(client, LLMClient)
    assert client.provider == "openai" and client.model == "m"
