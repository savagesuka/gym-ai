# Архитектура gym-ai (K-2)

## 1. Назначение

`gym-ai` — система нейронного поиска (Neural IR) с RAG и LLM-агентом для персональных
программ тренировок и питания. Пользователь проходит онбординг, получает варианты недельной
программы, ведёт тренировки; агент адаптирует следующую тренировку, подбирает питание и
отвечает в чате с опорой на базу знаний.

## 2. Поток данных

```mermaid
flowchart TD
    UI["Streamlit UI (U-0…U-10)"] --> S["services.py — фасад K-2"]
    S --> PLAN["agent/planner.py — планировщик (A-3/A-6)"]
    S --> ADAPT["agent/adaptation.py — адаптация (A-4/A-5)"]
    S --> NUT["agent/nutrition.py — питание (A-8)"]
    S --> ORCH["agent/orchestrator.py — чат (A-7)"]
    ORCH --> S
    ORCH --> RET
    PLAN --> RET["retrieval-фасад: find_exercises / find_knowledge / substitute_exercise"]
    ADAPT --> RET
    NUT --> RET
    S --> RET
    PLAN --> LLM["llm/client.py — LLMClient / MockLLM (A-0)"]
    ORCH -. опционально .-> LLM
    NUT -. опционально .-> LLM
    RET --> IDX["FAISS-индекс RAG (R-1…R-8) / LocalRetrieval (mock)"]
    RET --> KB["data/kb + data/exercises.json"]
    S --> STORE["InMemoryStore (K-2) → SQLite storage (U-1)"]
    ADAPT --> RULES["docs/agent_rules.md — правила прогрессии"]
    PLAN --> KB
    NUT --> MEALS["data/meals.json + data/products.json"]
```

## 3. Слои и ответственность

| Слой | Файлы | Ответственность |
|---|---|---|
| Контракты | `src/gym_ai/schemas.py` | Pydantic-модели всех сущностей, единые для UI/AGENT/storage |
| Фасад | `src/gym_ai/services.py` | Функции K-2, in-memory store для mock/тестов, переключение mock/real |
| Домен | `src/gym_ai/domain/` | BMI, BMR (Mifflin–St Jeor), TDEE, калории/БЖУ, предупреждения |
| LLM | `src/gym_ai/llm/` | Провайдеры (OpenAI-совместимый API / Ollama / mock), structured output |
| Агент | `src/gym_ai/agent/` | Планировщик, адаптация, питание, оркестратор чата |
| Retrieval | `src/gym_ai/retrieval/` (PR RAG) | Эмбеддинги, FAISS-индекс, BM25+RRF, query understanding, фасад поиска |
| Mock-retrieval | `src/gym_ai/local_retrieval.py` | Лексический поиск по каталогу/KB без моделей — для mock-режима и тестов |
| Данные | `data/` | `exercises.json`, `kb/`, `products.json`, `meals.json`, `fixtures/`, `seed/` |

**Границы владения:** UI импортирует только `services.py`; AGENT вызывает retrieval только через
`find_exercises / find_knowledge / substitute_exercise`; RAG читает только `data/`.
Модели `RetrievedDoc` и `SearchFilters` в `schemas.py` совместимы с локальными моделями RAG
(`src/gym_ai/retrieval/models.py`), включая обратно совместимые поля `prefer_ids`, `family_ids`,
`exclude_ids`.

## 4. Потоки

### 4.1 Онбординг и программа
1. UI сохраняет `UserProfile` (`services.save_profile`).
2. `calc_profile_preview` считает BMI/BMR/TDEE/калории/БЖУ и предупреждения (A-1).
3. `generate_plan_options(user_id)` → планировщик:
   - выбирает сплит по дням/опыту (`choose_split`);
   - для каждого слота дня ищет кандидатов через `retrieval.find_exercises` с фильтрами
     (мышцы, оборудование, запрещённые теги травм, сложность, home_context);
   - детерминированно собирает черновик `WeekPlan` (сеты/повторы/отдых/RIR/причины);
   - при наличии LLM передаёт черновик и кандидатов в `generate_structured(WeekPlan)`,
     валидирует ответ (4–8 упражнений, без дублей/запретов/чужого оборудования, `target_weight_kg=null`)
     и при ошибке делает 1 repair-вызов, затем fallback на черновик;
   - возвращает 3 варианта: `conservative / balanced / intense`.
4. `set_active_plan` фиксирует выбранный вариант.

### 4.2 Тренировка и адаптация
1. `get_today_workout` отдаёт следующий день активного плана (по числу логов).
2. UI собирает `WorkoutLog` (подходы, вес, повторы, RPE, готовность, боль) → `submit_workout`.
3. `adaptation.adapt` считает статистику по упражнениям, применяет правила `docs/agent_rules.md`,
   возвращает `AdaptationResult` (`next_day`, `changes` с причинами, `flags`, `citations`) и
   обновляет `PlanState` (переданный объект мутируется; фасад сохраняет его в store).
4. Фасад применяет `changes` ко всем дням плана (`apply_changes_to_plan`) и подменяет
   `next_day` результатом, чтобы прогрессия сохранялась к следующему повтору упражнений.

### 4.3 Питание
`generate_nutrition_plan` → `nutrition.build_nutrition_plan`: цели из A-1, фильтрация блюд по
диете и нелюбимым продуктам, подбор меню на 7 дней (1–3 перекуса, случайный поиск с фиксированным
seed), ±10% по калориям и ±15% по белку (иначе — ближайшее меню + пояснение в `notes`),
дисклеймер и цитаты KB. `swap_meal` заменяет блюдо на альтернативу того же типа с близким КБЖУ.

### 4.4 Чат-агент
`ask_agent` → `orchestrator.handle_message`: guardrails (красные флаги), маршрутизация интентов
(боль, замена, болезнь/перерыв, пропуск, объяснение, прогресс, питание, пересборка плана,
help, knowledge-fallback), вызов инструментов фасада; ответ содержит `actions`, `citations`
(`RetrievedDoc`), `updated_entities`. История хранится в `store.chat_history`.

## 5. Режимы работы

| Режим | Env | Retrieval | LLM |
|---|---|---|---|
| Mock (по умолчанию) | `USE_MOCKS=1`, `LLM_PROVIDER=mock` | `LocalRetrieval` по `data/seed` (K-3) | `MockLLM` (детерминированно, без ключей) |
| Real | `USE_MOCKS=0`, `LLM_PROVIDER=openai|ollama` | `RetrievalService` из PR RAG + FAISS-индекс (`artifacts/index`) | `LLMClient` (OpenAI-совместимый API / Ollama) |
| Тесты | — | `LocalRetrieval` по полному `data/` | `MockLLM` / скриптованные заглушки |

Real-retrieval подключается ленивым импортом в `GymServices._build_retrieval`; если модуль
`gym_ai.retrieval` ещё не смержен, выбрасывается понятная ошибка с подсказкой использовать
`USE_MOCKS=1`.
