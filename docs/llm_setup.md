# Настройка LLM (A-0)

LLM-слой — `src/gym_ai/llm/client.py`. Поддерживаются провайдеры:

| `LLM_PROVIDER` | Назначение | Что нужно |
|---|---|---|
| `mock` (по умолчанию) | тесты, демо и разработка без ключей | ничего; ответы детерминированные |
| `openai` | OpenAI, OpenRouter, любой OpenAI-совместимый API | `LLM_API_KEY`, `LLM_MODEL`, при необходимости `LLM_BASE_URL` |
| `ollama` | локальная модель | поднятый Ollama (`http://localhost:11434/v1`), `LLM_MODEL` |

## Переменные окружения

Из `.env` (или окружения; `python-dotenv` подхватывается автоматически, если установлен):

```dotenv
LLM_PROVIDER=mock           # mock | openai | ollama
LLM_API_KEY=                # ключ провайдера (не коммитить!)
LLM_MODEL=                  # например gpt-4o-mini / qwen2.5:7b-instruct
LLM_BASE_URL=               # например https://openrouter.ai/api/v1 или http://localhost:11434/v1
LLM_TIMEOUT=60
LLM_PROVIDER_FALLBACK=mock  # зарезервировано; при ошибках агент использует шаблоны
```

- Для OpenAI: `LLM_PROVIDER=openai`, `LLM_API_KEY=sk-...`, `LLM_MODEL=gpt-4o-mini`.
- Для OpenRouter: `LLM_BASE_URL=https://openrouter.ai/api/v1`, ключ OpenRouter, модель вида
  `openai/gpt-4o-mini` или `qwen/qwen-2.5-72b-instruct`.
- Для Ollama: `ollama pull qwen2.5:7b-instruct`, затем `LLM_PROVIDER=ollama`,
  `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=qwen2.5:7b-instruct`
  (ключ не нужен, клиент подставит `ollama`).

Ключи не логируются и не должны попадать в репозиторий (`.env` в `.gitignore`,
используйте `.env.example`).

## Как это работает

- `LLMClient.chat(messages, temperature=None)` — обычный чат (используется для опциональной
  формулировки советов по питанию; при ошибке — шаблон).
- `LLMClient.generate_structured(prompt, schema, system=None, retries=2, temperature=0.2)`:
  1. добавляет к system JSON-схему `schema.model_json_schema()` и требование вернуть только JSON;
  2. парсит ответ (`extract_json_candidates` снимает ```json-обёртки и ищет JSON-объекты);
  3. валидирует Pydantic-моделью;
  4. при ошибке добавляет ответ ассистента и текст ошибки и повторяет запрос (не более `retries`);
  5. после исчерпания попыток бросает `StructuredOutputError`.
- `MockLLM.generate_structured` вытаскивает JSON-черновик, вложенный в промпт (планировщик кладёт
  валидный `WeekPlan` в fenced-блок). Поэтому весь LLM-путь планировщика проверяется без сети.
- `build_llm(provider=None, **kwargs)` возвращает `MockLLM` для `mock` и `LLMClient` иначе.

## Поведение при недоступной LLM

- Планировщик: 1 repair-вызов при ошибке валидации → детерминированный fallback (черновик).
  Исключение провайдера → сразу fallback. Диагностика: `GymServices.last_diagnostics`
  (`llm_calls`, `llm_valid`, `repairs`, `fallbacks`).
- Питание/адаптация/оркестратор: шаблонные тексты на русском, без обращений к LLM.
- Чат: инструменты и изменения плана/питания выполняются детерминированно; LLM не меняет числа
  и не выбирает упражнения вне каталога.

## Проверка

```bash
# без ключей (mock)
python -m pytest -q

# быстрый смоук реального провайдера (если есть ключ/локальная модель)
python -c "from gym_ai.llm import build_llm; print(build_llm().chat([{'role':'user','content':'привет'}]))"
```
