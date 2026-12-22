# Roadmap проекта gym-ai

Система нейронного поиска (Neural Information Retrieval) с RAG и LLM-агентом для персональных программ тренировок и питания. Интерфейс — Streamlit. Команда — 4 человека.

> **Как читать этот файл.** Каждая задача ниже — отдельный GitHub issue. Заголовок `### <ID> · <Название>` — название issue, блок под ним — тело issue. В строке под заголовком указаны роль (`role:*`), этап (`stage:*`), приоритет (`P0`–`P2`), оценка в часах, неделя, зависимости и что задача блокирует. Оценки ориентировочные.

---

## 1. Продукт и рамки MVP

Пользователь:

1. Проходит онбординг: пол, возраст, рост, вес, цель (похудение / поддержание / набор), опыт, сколько дней в неделю готов тренироваться, место и оборудование, травмы и ограничения, сон / активность / шаги, пищевые ограничения.
2. Получает расчёт КБЖУ под цель и 2–3 варианта недельной программы, сгенерированные агентом с опорой на базу знаний (RAG).
3. Выбирает вариант, идёт на тренировку, вводит вес, повторы, RPE и самочувствие.
4. Получает адаптированную следующую тренировку: веса, повторы, замены упражнений — каждое изменение с объяснением почему.
5. Получает план питания (КБЖУ + меню) под цель и ограничения.
6. Может общаться с агентом в чате: «замени присед из-за колена», «заболел на неделю», «почему +2.5 кг?», «пересмотри питание».
7. Видит прогресс: вес тела, объём нагрузки, посещаемость, личные рекорды.

**Вне рамок MVP** (не делаем, если останется время — P2): авторизация и мультиаккаунтность, интеграция с носимыми устройствами, видеоанализ техники, платежи, мобильное приложение, медицинские рекомендации и диагностика.

---

## 2. Роли

| Роль | Label | Человек | Зона ответственности | Ключевые артефакты |
|---|---|---|---|---|
| DATA | `role:data` | 1 | Датасет упражнений, база знаний, блюда, golden set, фикстуры, валидация | `data/`, `scripts/build_exercises.py`, `scripts/validate_data.py`, `docs/DATA_CARD.md` |
| RAG | `role:rag` | 2 | Эмбеддинги, чанкинг, векторный индекс, гибридный поиск, фасад поиска, оценка retrieval | `src/gym_ai/retrieval/`, `scripts/build_index.py`, `scripts/eval_retrieval.py`, `reports/retrieval_eval.md` |
| AGENT | `role:agent` | 3 | LLM-клиент, калькуляторы, планировщик недели, движок адаптации, питание, оркестратор, оценка агента | `src/gym_ai/llm/`, `src/gym_ai/domain/`, `src/gym_ai/agent/`, `schemas.py`, `services.py`, `scripts/eval_agent.py`, `docs/agent_rules.md`, `reports/agent_eval.md` |
| UI | `role:ui` | 4 | Streamlit-приложение, хранение, все экраны, интеграция, деплой, README | `src/gym_ai/ui/`, `src/gym_ai/storage/`, `.streamlit/`, `README.md` |

---

## 3. Принцип конвейера

Этапы идут цепочкой `DATA → RAG → AGENT → UI`. На **реальные** данные предыдущего этапа следующий садится только после его gate (раздел 4). Но никто никого не ждёт: в дни 1–2 замораживаются контракты и mock-реализации, после чего каждый этап заранее делает подготовительные задачи на seed-данных и моках.

```
Этап 1 DATA (нед. 1–2) ── data-v1.0 ──▶ Этап 2 RAG (нед. 3) ── retrieval-v1.0 ──▶
Этап 3 AGENT (нед. 4) ── agent-v1.0 ──▶ Этап 4 UI (нед. 5) ── ui-v1.0 ──▶ Этап 5 (нед. 6)

Параллельно, без ожидания gate:
  RAG   : R-0, R-1, R-2 (нед. 1–2, на seed-данных)
  AGENT : A-0, A-1, A-2, A-3 (нед. 1–2, на моках)
  UI    : U-0…U-7 (нед. 1–4, все экраны на моках)
  DATA  : поддержка и правки по issues (нед. 3+)
```

**Контракт раньше кода:**

1. В дни 1–2 пишутся `src/gym_ai/schemas.py` (Pydantic-модели) и `src/gym_ai/services.py` (фасад с mock-реализациями), плюс seed-набор `data/seed/`.
2. UI импортирует только `services.py`; AGENT — только retrieval-фасад (`find_exercises`, `find_knowledge`, `substitute_exercise`); RAG читает только `data/`; DATA пишет только в `data/`.
3. Каждый модуль сдаётся с рабочим mock-режимом (`USE_MOCKS=1`) и тестами, поэтому следующий этап не ждёт реальную реализацию.
4. Переключение мока на реальную реализацию — отдельная короткая задача после gate (A-6, U-8).

---

## 4. Вехи и handoff

| Gate | Тег | Кто сдаёт | Артефакты | Критерий приёмки |
|---|---|---|---|---|
| G0 | `contracts-v1` | AGENT (+RAG, UI) | `schemas.py`, `services.py` (mock), `data/seed/`, CI | контрактные тесты зелёные; UI проходит все экраны на моках |
| G1 | `data-v1.0` | DATA | `exercises.json`, `taxonomy.json`, `synonyms_ru.json`, `kb/`, `products.json`, `meals.json`, `eval/retrieval_queries.json`, `fixtures/`, `DATA_CARD.md` | `validate_data` проходит; объёмы выполнены; ревью RAG |
| G2 | `retrieval-v1.0` | RAG | индекс + манифест, retrieval-фасад, `reports/retrieval_eval.md` | контрактные тесты; метрики достигнуты; оценка воспроизводима |
| G3 | `agent-v1.0` | AGENT | planner, adaptation, nutrition, orchestrator, `reports/agent_eval.md` | сценарии проходят; constraints 100%; валидный JSON ≥98%; guardrails 0 нарушений |
| G4 | `ui-v1.0` | UI | приложение, storage, README, деплой | e2e-демо проходит в real-режиме; ссылка на деплой |
| G5 | `v0.1` | все | релиз, документация, отчёт и презентация | приёмка MVP (раздел 14) пройдена |

Требования к handoff-комментарию в закрываемом issue: список артефактов, команды запуска/пересборки, что изменилось в контракте (если менялось), известные ограничения.

---

## 5. График

| Неделя | DATA | RAG | AGENT | UI | Gate |
|---|---|---|---|---|---|
| дни 1–2 | K-3 | K-1 | K-2 | ревью K-2 | **M0** `contracts-v1` |
| 1 | D-1, D-2, D-3, D-5 | R-0, R-1 | A-0, A-1, A-2 | U-0, U-1 | |
| 2 | D-4, D-6, D-7, D-8 | R-2, старт R-4/R-5 | A-3, старт A-4 | U-2, U-3, старт U-4 | **M1** `data-v1.0` |
| 3 | поддержка | R-3…R-8 | A-4, A-5, старт A-7 | U-4, U-5, U-6 | **M2** `retrieval-v1.0` |
| 4 | поддержка | R-9 | A-6, A-7, A-8, A-9 | U-7 | **M3** `agent-v1.0` |
| 5 | — | R-9 | A-10 | U-8, U-9 | **M4** `ui-v1.0` |
| 6 | S-1 | S-1 | S-1 | U-10, S-2 | **M5** `v0.1` |

**Milestones:** `M0 Старт и контракты` · `M1 Датасет и база знаний` · `M2 Нейропоиск` · `M3 Агент и адаптация` · `M4 Streamlit-приложение` · `M5 Релиз и защита`.

**Примечания к графику:**

- R-4 и R-5 можно начинать в конце недели 2 на seed-индексе: логика retriever'а не зависит от полного каталога.
- A-4 стартует в конце недели 2 на seed/мини-фикстурах; финальные тесты — на `data/fixtures/` после G1.
- UI в неделях 1–4 работает на моках; единственная задача, которая ждёт `agent-v1.0`, — U-8 (интеграция).
- Если R-8 (оценка retrieval) сдвигается, AGENT не блокируется: A-6 стартует сразу после появления R-7 (фасад).
- Неделя 3 у RAG плотная (R-3…R-8). При перегрузе R-9 (поддержка) переносится на неделю 4, а R-5 можно упростить до RRF без реранкера — решение фиксируется в отчёте R-8.

---

## 6. Правила, чтобы не мешать друг другу

1. **Зоны владения.** DATA — `data/`, `scripts/build_exercises.py`, `scripts/validate_data.py`; RAG — `src/gym_ai/retrieval/`, `scripts/build_index.py`, `scripts/eval_retrieval.py`; AGENT — `src/gym_ai/llm/`, `src/gym_ai/domain/`, `src/gym_ai/agent/`, `scripts/eval_agent.py`; UI — `src/gym_ai/ui/`, `src/gym_ai/storage/`, `.streamlit/`. Общие файлы `src/gym_ai/schemas.py` и `src/gym_ai/services.py` меняются только PR-ом с approve владельца (AGENT) и затронутого разработчика.
2. **Точки входа.** UI импортирует только `services.py`. AGENT вызывает retrieval только через `find_exercises`, `find_knowledge`, `substitute_exercise`. RAG читает только `data/`. Импорт внутренностей чужих модулей запрещён.
3. **Моки обязательны.** Каждый модуль сдаётся с mock-режимом (`USE_MOCKS=1`), тестами и README в своей папке. Следующий этап не ждёт реальную реализацию.
4. **GitHub.** Каждая задача — issue с полями «Как делать / Выход / Готово, когда / Зависит / Блокирует». Labels: `role:data|rag|agent|ui`, `stage:0…5`, `P0|P1|P2`, `type:feature|research|eval|docs|test`, `handoff`, `blocked`. Проект: Backlog → Ready → In Progress → Review → Done, поля Role, Stage, Estimate.
5. **Ветки и ревью.** `main` защищена. Ветка `feat/<id>-<краткое>` (например `feat/d-2-exercises`), PR с `Closes #N` и 1 approve другого участника (data — RAG или AGENT; retrieval — AGENT; ui — AGENT или RAG). Мелкие опечатки в чужих файлах не правим — issue с меткой `handoff`.
6. **Если нужно от соседа.** Создай issue с меткой `handoff`, @упомяни соседа, опиши что именно нужно и зачем. Сосед отвечает/чинит в ближайший слот (SLA 24 ч). Автор не блокируется: продолжает на моке. Метка `blocked` ставится только если без ответа совсем никак.
7. **Gate.** Этап сдан, когда issue закрыт, стоит git-тег, CI зелёный, в handoff-комментарии есть артефакты и команды запуска. После gate ломающие изменения контракта запрещены — только обратно совместимые, с новой версией контракта.

---

## 7. GitHub: метки, milestones, шаблон issue

**Labels:**

- роли: `role:data`, `role:rag`, `role:agent`, `role:ui`
- этапы: `stage:0-kickoff`, `stage:1-data`, `stage:2-retrieval`, `stage:3-agent`, `stage:4-ui`, `stage:5-release`
- приоритет: `P0` (must-have для MVP), `P1` (нужно к защите), `P2` (nice-to-have)
- типы: `type:feature`, `type:research`, `type:eval`, `type:docs`, `type:test`
- прочее: `handoff`, `blocked`

**Milestones:** `M0 Старт и контракты`, `M1 Датасет и база знаний`, `M2 Нейропоиск`, `M3 Агент и адаптация`, `M4 Streamlit-приложение`, `M5 Релиз и защита`.

**Шаблон issue** (`.github/ISSUE_TEMPLATE/task.md`):

```markdown
## Роль и этап
## Зависит от / Блокирует
## Как делать
## Выход (артефакты)
## Готово, когда (чек-лист)
```

**Шаблон PR** (`.github/PULL_REQUEST_TEMPLATE.md`):

```markdown
Closes #

## Что сделано
## Как проверить
- [ ] тесты/линтер зелёные
- [ ] артефакты из DoD на месте
- [ ] контракт не сломан (или описано изменение)
```

---

## 8. Этап 0 — Kickoff (дни 1–2, все)

**Цель этапа:** заморозить контракты, поднять репозиторий и выдать seed-набор, чтобы все четыре роли дальше работали параллельно и независимо. После G0 менять `schemas.py` и сигнатуры `services.py` можно только через PR с approve AGENT и затронутого разработчика.

### K-1 · Репозиторий, CI и правила

`role:rag` · `stage:0` · `P0` · ~3 ч · дни 1–2 · зависит: — · блокирует: K-2, все задачи

- **Как делать:**
  1. Создать структуру: `src/gym_ai/` (пакеты `domain`, `retrieval`, `llm`, `agent`, `storage`, `ui` с `__init__.py`, файлы `schemas.py`, `services.py`), `data/`, `scripts/`, `tests/`, `reports/`, `docs/`.
  2. `requirements.txt` (Python 3.11+): `streamlit`, `pydantic>=2`, `python-dotenv`, `pandas`, `numpy`, `sentence-transformers`, `faiss-cpu`, `rank-bm25`, `openai`, `plotly`, `pytest`, `ruff`; опционально `nltk` (SnowballStemmer для русского). Зафиксировать версии.
  3. `.gitignore`: `.env`, `.venv/`, `__pycache__/`, `data/raw/`, `data/app.db`, `artifacts/cache/`, `artifacts/index/`, `.streamlit/secrets.toml`, кэши инструментов; `.env.example` со всеми переменными (`LLM_*`, `EMBEDDING_MODEL`, `USE_MOCKS`).
  4. GitHub Actions `.github/workflows/ci.yml`: на push/PR — Python 3.11, установка зависимостей, `ruff check src scripts tests`, `pytest -q` (тяжёлые тесты с моделями помечать `@pytest.mark.slow` и исключать из быстрого прогона); job `data-validate`, запускающий `python scripts/validate_data.py` (до появления скрипта — no-op).
  5. Создать шаблоны `.github/ISSUE_TEMPLATE/task.md` и `.github/PULL_REQUEST_TEMPLATE.md` (раздел 7), labels и milestones, проект с колонками Backlog → Ready → In Progress → Review → Done.
  6. Включить защиту `main` (PR + 1 approve) или зафиксировать договорённость в README, если тариф репозитория не позволяет.
  7. Скелет README: описание, стек, структура, как запускать тесты.
- **Выход:** структура репозитория, CI, шаблоны, labels/milestones/доска, README-скелет.
- **Готово, когда:** чистый клон проходит `pip install -r requirements.txt`, `ruff check` и `pytest`; все четыре участника в репозитории; тестовый PR показывает шаблон и зелёный CI.

### K-2 · Архитектура, контракты и mock-фасад

`role:agent` (ревью: RAG, UI) · `stage:0` · `P0` · ~4 ч · дни 1–2 · зависит: K-1 · блокирует: K-3, R-1, A-0, U-1

- **Как делать:**
  1. `docs/architecture.md`: mermaid-схема потока данных `Streamlit UI → services.py → (agent orchestrator → LLM + retrieval facade + domain rules) → storage`; отдельно RAG-поток `data/ → build_index → index → retriever → RetrievedDoc`; описать, кто какие файлы читает и пишет.
  2. `src/gym_ai/schemas.py` (Pydantic v2) — модели:
     - `UserProfile`: user_id, name, sex (`male|female`), age, height_cm, weight_kg, goal (`cut|maintain|bulk`), experience (`beginner|intermediate|advanced`), days_per_week (2–6), training_place (`gym|home`), equipment (list[str]), injuries (list[str]), medical_notes (list[str]), dietary (list[str]), disliked_products (list[str]), sleep_hours, steps_per_day, activity_level (`sedentary|light|moderate|high`), updated_at.
     - `Exercise`: id, name_ru, name_en, aliases, primary_muscles, secondary_muscles, equipment, movement_pattern, difficulty, technique (4–7 шагов), mistakes, contraindications (load tags), substitutes (id упражнений), media_url, source, license.
     - `RetrievedDoc`: id, kind (`exercise|knowledge|meal`), title, text, score, metadata (dict), source.
     - `PlanExercise`: exercise_id, name_ru, sets, rep_min, rep_max, rest_sec, target_weight_kg (float или null), rir, note, technique_short.
     - `WorkoutDay`: day_index, title, focus_muscles, exercises, estimated_minutes.
     - `WeekPlan`: plan_id, user_id, variant (`conservative|balanced|intense`), created_at, goal, split_name, days_per_week, days, summary, rationale, citations.
     - `SetLog`: set_index, weight_kg, reps, rpe, done. `ExerciseLog`: exercise_id, target_sets, target_rep_min, target_rep_max, target_weight_kg, sets, note, pain, pain_location, substituted_from. `Readiness`: sleep_quality, soreness, energy, stress (1–5). `WorkoutLog`: log_id, user_id, plan_id, day_index, date, entries, readiness, duration_min, note.
     - `Change`: exercise_id, exercise_name, change_type (`increase_weight|increase_reps|hold|decrease_weight|deload|replace|change_sets|rotate_reps|no_change`), field, old_value, new_value, reason.
     - `AdaptationResult`: next_day, changes, summary, flags (`see_doctor`, `deload_week`, `return_week` и т.п.), citations.
     - `PlanState`: plan_id, user_id, last_deload_at, last_log_at, exercise_states (по exercise_id: consecutive_failures, stagnant_weeks, last_e1rm, last_weight_kg).
     - `Meal`: id, name, meal_type (`breakfast|lunch|dinner|snack`), kcal, protein_g, fat_g, carbs_g, tags, ingredients (`{product_id, grams}`), minutes, instructions_short. `DayMenu`: day_index, meals, totals. `NutritionPlan`: user_id, goal, bmr, tdee, calories, protein_g, fat_g, carbs_g, days, notes, citations.
     - `AgentReply`: text, actions (list[dict]), citations (list[RetrievedDoc]), updated_entities.
     - `ProfileCalculations`: bmi, bmr, tdee, target_kcal, protein_g, fat_g, carbs_g, weekly_rate_kg, eta_weeks, warnings.
     - `ProgressSummary`: weight_series, weekly_volume, adherence, prs, readiness_avg, summary.
     - `SearchFilters`: include_muscles, exclude_muscles, include_equipment, exclude_equipment, exclude_load_tags, difficulty_max, category, goals, levels, home_context.
  3. `src/gym_ai/services.py`: фасад с сигнатурами `get_profile(user_id)`, `save_profile(profile)`, `calc_profile_preview(profile) -> ProfileCalculations`, `generate_plan_options(user_id) -> list[WeekPlan]`, `set_active_plan(user_id, plan_id)`, `get_active_plan(user_id)`, `get_today_workout(user_id) -> WorkoutDay`, `submit_workout(log: WorkoutLog) -> AdaptationResult`, `generate_nutrition_plan(user_id) -> NutritionPlan`, `swap_meal(user_id, day_index, meal_index) -> NutritionPlan`, `ask_agent(user_id, message) -> AgentReply`, `get_history(user_id) -> list[WorkoutLog]`, `get_progress(user_id) -> ProgressSummary`, `add_body_weight(user_id, weight_kg, date)`. Плюс retrieval-фасад (Protocol): `find_exercises(query, filters, k) -> list[RetrievedDoc]`, `find_knowledge(query, filters, k) -> list[RetrievedDoc]`, `substitute_exercise(exercise_id, reason, constraints, k) -> list[RetrievedDoc]`. Mock-реализации читают `data/seed/`, возвращают детерминированные данные, валидные по схемам; выбор реализации — по `USE_MOCKS` (по умолчанию `1`).
  4. `docs/contracts.md`: сигнатуры, семантика фильтров (см. R-4), коды ошибок, примеры JSON для всех сущностей.
  5. `tests/test_contracts.py`: валидация схем на примерах, вызовы всех функций фасада в mock-режиме, проверка типов возврата.
- **Выход:** `docs/architecture.md`, `docs/contracts.md`, `schemas.py`, `services.py` (mock), контрактные тесты.
- **Готово, когда:** `USE_MOCKS=1` все функции фасада отрабатывают на seed; тесты зелёные; UI и AGENT подтвердили, что контракта достаточно для их экранов и логики; схемы объявлены замороженными.

### K-3 · Seed-набор для параллельной разработки

`role:data` · `stage:0` · `P0` · ~2 ч · дни 1–2 · зависит: K-2 (черновик схем) · блокирует: R-1, R-2, A-3, U-2

- **Как делать:**
  1. Создать `data/seed/`: `exercises.json` (15–20 упражнений: жим лёжа, присед, становая, подтягивания, отжимания, тяга гантели, жим стоя, планка и т.п. — разные мышцы и оборудование), `kb/` (4–5 мини-документов: full-body сплит, прогрессия, дефицит калорий, сон, замена упражнений), `products.json` (10 продуктов), `meals.json` (6 блюд), `profiles.json` (2 профиля: новичок-похудение-зал, опытный-набор-зал), `logs.json` (2 лога), `toy_queries.json` (10 запросов для черновой проверки поиска).
  2. Всё строго по схемам из K-2; `README.md` в `data/seed/` — что в каждом файле и для чего.
- **Выход:** seed-набор.
- **Готово, когда:** RAG строит на seed индекс и находит «жим лёжа»; mock-фасад возвращает данные из seed; тесты K-2 проходят.

---

## 9. Этап 1 — DATA (недели 1–2) · `role:data`

**Цель этапа:** к концу недели 2 отдать `data-v1.0` — полный каталог упражнений, базу знаний для RAG, блюда, golden set и фикстуры. После G1 DATA переходит в режим поддержки: правки по `handoff`-issues от RAG/AGENT/UI, обновление данных под найденные дыры.

### D-1 · Источники данных и лицензии

`role:data` · `stage:1` · `P0` · ~3 ч · нед. 1 · зависит: — · блокирует: D-2, D-4

- **Как делать:**
  1. Проверить источники упражнений: free-exercise-db (Unlicense, ~800 упражнений, английский, есть изображения), wger (CC-BY-SA), открытые альтернативы ExerciseDB. Для каждого выписать: поля, объём, язык, наличие картинок, лицензию и требования атрибуции, способ скачивания (raw URL / API / дамп).
  2. Подобрать 6–10 открытых источников по тренировкам, питанию и восстановлению (WHO, NHS, ACSM/ISSN-обзоры, Examine и т.п.) — только как опору для фактов KB, без копирования текста.
  3. Зафиксировать решение: каталог = free-exercise-db + ручные дополнения; KB пишем сами по источникам.
  4. Написать `scripts/download_exercises.py`: скачивает исходный JSON free-exercise-db в `data/raw/` (папка в `.gitignore`), печатает количество записей.
- **Выход:** `docs/data_sources.md` (таблица источников: ссылка, лицензия, объём, что берём, риски), `scripts/download_exercises.py`.
- **Готово, когда:** у каждого источника указаны лицензия, объём и ссылка; скрипт скачивает данные; в документе зафиксировано итоговое решение и правила атрибуции.

### D-2 · Каталог упражнений

`role:data` · `stage:1` · `P0` · ~8 ч · нед. 1 · зависит: D-1, K-3 · блокирует: D-3, D-6, D-7, R-3, A-3

- **Как делать:**
  1. `scripts/build_exercises.py`: маппинг полей источника в схему `Exercise`; `id = slug(name_en)` (латиница, дефисы); мышцы и оборудование переводятся в id из `taxonomy.json` (черновик D-3 делается параллельно); оборудование `body only` → `bodyweight`, `e-z curl bar` → `barbell`, мячи/блоки по словарю.
  2. Перевод названий: батчами по 30 через LLM с промптом «переведи название упражнения на русский так, как его называют в зале; верни JSON: name_ru, aliases (3–6 народных названий)»; затем ручная проверка топ-100 по популярности (штанга, гантели, базовые тренажёры).
  3. Инструкции источника перевести и сжать до 4–7 шагов техники на русском (повелительное наклонение, без воды). Сгенерировать 2–4 «частые ошибки» (LLM по тексту техники + выборочная ручная проверка).
  4. Проставить теги нагрузки в `contraindications`: `knee_load`, `lower_back_load`, `shoulder_overhead`, `wrist_load`, `high_impact` — по паттерну движения, затем ручная проверка.
  5. `substitutes`: после сборки каталога прогнать скрипт — для каждого упражнения 2–4 замены с тем же `movement_pattern` и хотя бы одной общей основной мышцей; приоритет — то же оборудование; отсортировать по пересечению мышц.
  6. Заполнить `media_url` (raw URL изображения из free-exercise-db), `source`, `license`.
  7. Вывести статистику: количество упражнений по группам мышц, оборудованию, паттернам, сложности. Приложить в PR 10 случайных карточек.
- **Выход:** `data/exercises.json` — 150–250 упражнений, все основные группы мышц, зал и дом.
- **Готово, когда:** обязательные поля заполнены у ≥90% карточек (100% — id, name_ru, мышцы, оборудование, паттерн, сложность, техника, теги нагрузки); сборка воспроизводима одной командой; статистика покрытия приложена.

### D-3 · Таксономия и словарь синонимов

`role:data` · `stage:1` · `P0` · ~5 ч · нед. 1 · зависит: D-2 (черновик) · блокирует: D-2 (финал), D-4, D-6, R-6

- **Как делать:**
  1. `data/taxonomy.json`:
     - `muscle_groups` (16): chest, back_lats, back_upper, lower_back, quads, hamstrings, glutes, calves, shoulders_front, shoulders_side, shoulders_rear, biceps, triceps, forearms, abs, obliques;
     - `equipment` (10): barbell, dumbbell, machine, cable, bodyweight, kettlebell, bands, pullup_bar, bench, home_basic;
     - `patterns` (10): horizontal_push, vertical_push, horizontal_pull, vertical_pull, squat, hinge, lunge, carry, core, isolation;
     - `difficulty`: beginner, intermediate, advanced; `load_tags`: knee_load, lower_back_load, shoulder_overhead, wrist_load, high_impact; `goals`: cut, maintain, bulk; `dietary_tags`: vegan, vegetarian, lactose_free, gluten_free, halal, quick_15, budget, high_protein.
     - У каждого элемента: `id`, `name_ru`, `synonyms` (русские синонимы и сленг).
  2. `data/synonyms_ru.json`:
     - `query_terms`: сленг и народные названия мышц/действий («банка», «бицуха», «трицепс», «плечи», «дельты», «ноги», «квадры», «пресс», «спина», «сушка», «масса», «набор», «похудение», «сила» и т.п., ≥60 терминов → канонические id/цели);
     - `exercise_aliases`: народные названия ≥50 популярных упражнений («румынка», «французский жим», «присед», «жим лёжа», «становая», «болгарка», «молотки», «трицепс на блоке» и т.п.) → exercise_id.
  3. `scripts/validate_taxonomy.py`: проверить, что все ссылки из `exercises.json` и `taxonomy.json` валидны, id уникальны, нет дублей синонимов, указывающих на разные сущности.
  4. В PR приложить таблицу «сленг → канон» (выборка 30 строк).
- **Выход:** `taxonomy.json`, `synonyms_ru.json`, скрипт валидации.
- **Готово, когда:** RAG подтвердил, что по словарю можно нормализовать 10 тестовых запросов; D-2 собирается с финальной таксономией без ошибок.

### D-4 · RAG-корпус знаний

`role:data` · `stage:1` · `P0` · ~8 ч · нед. 2 · зависит: D-1 · блокирует: D-6, R-3, A-3, A-8

- **Как делать:**
  1. Создать структуру `data/kb/{training,safety,recovery,nutrition}/`.
  2. Написать минимум 30 документов (список ниже). Формат: front-matter `id, title, category, goals[], levels[], tags[], sources[]`; тело 400–800 слов; H2-секции по одной мысли (это будущие чанки); конкретные числа, диапазоны, формулы — без воды, без обещаний и без медицинских диагнозов.
     - `training/`: full_body_2_3_days, upper_lower_4_days, ppl_5_6_days, home_workout_no_equipment, home_workout_dumbbells_bands, beginner_first_month, progressive_overload, double_progression, rir_rpe, deload, plateau, warmup, cardio_and_steps, stretching_mobility;
     - `safety/`: breathing_and_bracing, lower_back_safety, knee_safety, shoulder_safety, pain_red_flags;
     - `recovery/`: sleep, stress_and_recovery, soreness, missed_workouts_and_illness;
     - `nutrition/`: energy_balance, bmr_tdee_formulas, cutting_guide, bulking_guide, maintenance_guide, protein_fats_carbs, meal_timing, hydration, special_diets, meal_prep_tips.
  3. В каждом документе — практический блок «что делать», «частые ошибки»; в safety-документах — «когда остановиться и обратиться к врачу».
  4. `data/kb/README.md`: матрица покрытия «тема × цель × уровень» со ссылками на документы (без дыр по cut/maintain/bulk и beginner/intermediate/advanced).
  5. Ревью: RAG или AGENT проверяет 5 случайных документов на полноту и соответствие правилам, замечания — в PR.
- **Выход:** `data/kb/**/*.md` (≥30 документов), `data/kb/README.md`, `docs/kb_guide.md` (формат front-matter, правила написания и чанкования).
- **Готово, когда:** все документы с валидным front-matter; матрица покрытия заполнена; факты подкреплены источниками из `sources`; ревью пройдено.

### D-5 · Продукты и шаблоны приёмов пищи

`role:data` · `stage:1` · `P1` · ~5 ч · нед. 1 · зависит: D-1, K-2 · блокирует: A-8, U-5

- **Как делать:**
  1. `data/products.json`: 40–50 простых продуктов (курица, индейка, яйца, творог, йогурт, молоко, овсянка, рис, гречка, макароны, картофель, овощи, фрукты, орехи, масло, хлеб, рыба, бобовые и т.п.) — `{id, name_ru, category, kcal, protein_g, fat_g, carbs_g per 100g, tags[]}`. Значения — из открытых таблиц калорийности, источники указать в шапке файла.
  2. `data/meals.json`: 28–32 шаблона: `{id, name, meal_type, ingredients: [{product_id, grams}], tags, minutes, instructions_short}`; КБЖУ не вводить руками — считать из `products.json`.
  3. `scripts/build_meals.py` (или `check_meals.py`): пересчитывает `kcal/protein_g/fat_g/carbs_g` из ингредиентов и записывает в `meals.json`; проверяет: `kcal ≈ 4×белок + 9×жир + 4×углеводы` (±10%), все `product_id` существуют, теги из `dietary_tags`.
  4. Покрытие: ≥8 завтраков, ≥8 обедов, ≥8 ужинов, ≥5 перекусов; ≥10 блюд `quick_15`; для каждой диеты из фикстур (вегетарианская, без лактозы, без глютена, халяль) — минимум 2 варианта на каждый основной приём пищи; ≥10 блюд `high_protein`.
  5. Приложить в PR таблицу «блюдо → КБЖУ → теги» (выборка 10 блюд).
- **Выход:** `data/products.json`, `data/meals.json`, скрипт пересчёта.
- **Готово, когда:** скрипт проходит без ошибок; КБЖУ согласованы с ингредиентами; покрытие по типам приёмов и диетам выполнено.

### D-6 · Golden set для оценки retrieval

`role:data` · `stage:1` · `P1` · ~5 ч · нед. 2 · зависит: D-2, D-3, D-4 · блокирует: R-2 (финал), R-8

- **Как делать:**
  1. Составить `data/eval/retrieval_queries.json` — 60+ запросов на русском: `exercise_by_muscle` (15), `equipment/negations` (10), `slang/aliases` (10), `safety/injury` (10), `goal/program` (12), `nutrition/recovery` (8). Примеры: «упражнение на грудь без штанги», «замена приседу при боли в колене», «программа на 3 дня для новичка на массу», «румынка техника», «сколько белка на кг при похудении».
  2. Формат записи:

     ```json
     {
       "id": "q001",
       "query": "упражнение на грудь без штанги",
       "category": "equipment",
       "relevant": [
         {"kind": "exercise", "id": "dumbbell_bench_press", "grade": 2},
         {"kind": "exercise", "id": "push_up", "grade": 1}
       ],
       "notes": "штанга исключена; grade 2 — прямо отвечает, grade 1 — уместно"
     }
     ```

  3. Правила разметки: `grade 2` — прямо отвечает на запрос; `grade 1` — уместная альтернатива/частично релевантно; всё остальное не включается. У каждого запроса ≥1 релевантный объект; все id существуют в `exercises.json` или `kb`; запросы не дублируются.
  4. `reports/retrieval_eval_protocol.md`: определения Recall@k, MRR@10, nDCG@10 (см. R-2), правила категорий, как пополнять набор.
  5. Кросс-проверка: RAG проверяет 20% запросов (≥13) на адекватность разметки; спорные — обсуждаются и правятся.
- **Выход:** `data/eval/retrieval_queries.json` (60+), протокол оценки.
- **Готово, когда:** скрипт-валидатор D-8 подтверждает, что все id и поля валидны; RAG подтвердил разметку; протокол написан.

### D-7 · Фикстуры: профили, логи и сценарии

`role:data` · `stage:1` · `P1` · ~5 ч · нед. 2 · зависит: K-2, D-2 · блокирует: A-4, A-9

- **Как делать:**
  1. `data/fixtures/profiles/*.json` — 10 профилей (валидные `UserProfile`):
     - `p01` Анна, 28, ж, 165/72, cut, beginner, 3 дня, зал, без травм, сон 7, шаги 6000, moderate;
     - `p02` Иван, 35, м, 182/95, cut, beginner, 3 дня, зал, сон 6, шаги 4000, sedentary;
     - `p03` Олег, 24, м, 178/68, bulk, intermediate, 4 дня, зал, сон 8, 8000 шагов, light;
     - `p04` Мария, 31, ж, 170/62, maintain, intermediate, 4 дня, зал, травма «боль в колене (бег, глубокие приседания)», сон 7;
     - `p05` Дмитрий, 42, м, 176/88, cut, beginner, 2 дня, дом (dumbbell, bands, pullup_bar, bodyweight), сон 6.5, 7000 шагов;
     - `p06` Сергей, 22, м, 185/80, bulk, advanced, 5 дней, зал, сон 8, high;
     - `p07` Елена, 29, ж, 160/58, maintain, beginner, 3 дня, дом (bands, dumbbell, bodyweight), vegetarian + lactose_free, сон 7.5;
     - `p08` Павел, 38, м, 174/90, cut, intermediate, 4 дня, зал, травма «боль в пояснице», сон 5, шаги 5000, sedentary;
     - `p09` Алина, 26, ж, 168/60, bulk, beginner, 3 дня, зал, сон 7;
     - `p10` Виктор, 51, м, 170/82, maintain, beginner, 2 дня, зал, medical_notes: [«гипертония»], сон 7, 6000 шагов.

     Для каждого профиля указать реалистичный `equipment` (для зала — полный список из таксономии, для дома — только доступное).
  2. `data/fixtures/logs/*.json` — 9 сценариев (валидные `WorkoutLog` с целевыми параметрами упражнений в `ExerciseLog`):
     - `l01_all_top_rpe7`: все подходы выполнены, повторы у верхней границы, RPE 7–8 → ожидаем повышение веса;
     - `l02_mid_range_rpe8`: все подходы выполнены, повторы в середине диапазона, RPE 8 → ожидаем +1 повтор / удержание веса;
     - `l03_missed_reps_rpe9`: часть подходов ниже `rep_min`, RPE 9 → удержание;
     - `l04_rpe10_all_top`: верх диапазона, но RPE 10 → удержание (без повышения);
     - `l05_knee_pain`: `pain=true`, локация «колено», упражнения с `knee_load` → замена без повышения + флаг врача;
     - `l06_low_readiness`: сон 2, крепатура 5, энергия 2 → разгрузочная тренировка −10%, RPE ≤7;
     - `l07_gap_8_days`: последний лог 8 дней назад → возврат: −10% вес, −1 подход, без прогрессии неделю;
     - `l08_two_fails_history`: история из двух неудач подряд по упражнению → deload −10% по этому упражнению;
     - `l09_plateau_3weeks`: 3 недели без роста e1RM и повторов → ротация схемы повторов или замена вариации.
  3. `data/fixtures/expected.md`: таблица «сценарий → ожидаемые свойства результата» с конкретными числами, где возможно (например, «жим гантелей: 20 → 22.5 кг (верх тела +2.5), причина содержит “верх тела”»; «присед со штангой при knee_pain не остаётся в плане; флаг `see_doctor` установлен»). Формулировки — свойства, а не дословный текст.
  4. Прогнать фикстуры через валидатор D-8 (схемы + ссылки на упражнения из D-2/seed).
- **Выход:** 10 профилей, 9 логов, `expected.md`.
- **Готово, когда:** все файлы валидны по схемам; id упражнений существуют; у каждого сценария есть проверяемые ожидания; AGENT подтвердил, что фикстур достаточно для тестов A-4/A-5/A-9.

### D-8 · Валидатор данных, Data Card и тег `data-v1.0`

`role:data` · `stage:1` · `P0` · ~3 ч · нед. 2 · зависит: D-2…D-7 · блокирует: G1, всё дальше

- **Как делать:**
  1. `scripts/validate_data.py` (без внешних зависимостей, кроме stdlib/pydantic):
     - упражнения: уникальные id; обязательные поля; мышцы/оборудование/паттерны/теги из таксономии; `substitutes` существуют и не равны самому упражнению; техника ≥4 шагов;
     - KB: front-matter со всеми полями; уникальные id; тело 400–1200 слов; цели/уровни из допустимых;
     - продукты/блюда: КБЖУ > 0; ссылки на продукты и теги валидны; пересчёт КБЖУ ±10%;
     - golden set: id существуют, ≥1 релевантный объект, нет дублей запросов, grade ∈ {1,2};
     - фикстуры: валидны по схемам, id упражнений существуют.

     Печатать сводку (сколько чего) и завершаться с кодом 1 при ошибках.
  2. Подключить `python scripts/validate_data.py` в CI (job `data-validate` из K-1).
  3. `docs/DATA_CARD.md`: источники и лицензии; объёмы (упражнений, документов KB, блюд, запросов, профилей); что сгенерировано/переведено машиной и как проверялось; ограничения (не медицинский справочник, часть переводов машинная); как обновлять и пересобирать; версия.
  4. Убедиться, что `build_exercises.py`, скрипт блюд и валидатор запускаются из чистого клона; команды записать в `docs/DATA_CARD.md` и handoff-комментарий.
  5. Поставить git-тег `data-v1.0`, написать handoff-комментарий в issue: список артефактов, команды пересборки, известные пробелы.
- **Выход:** валидатор в CI, `DATA_CARD.md`, тег `data-v1.0`.
- **Готово, когда:** CI зелёный; `validate_data.py` проходит; RAG подтвердил, что данных достаточно для R-3; закрыты issues D-1…D-7.

---

## 10. Этап 2 — RAG (неделя 3; подготовка с недели 1) · `role:rag`

**Цель этапа:** к концу недели 3 отдать `retrieval-v1.0`: индекс по `data-v1.0`, retriever с гибридным поиском и фильтрами, фасад `find_exercises / find_knowledge / substitute_exercise`, отчёт по качеству. Подготовительные R-0…R-2 и черновики R-4/R-5 делаются в недели 1–2 на seed, не ожидая DATA.

### R-0 · Исследование эмбеддингов и бенчмарк

`role:rag` · `stage:2` · `P0` · ~5 ч · нед. 1 · зависит: K-1, K-2 · блокирует: R-1

- **Как делать:**
  1. Кандидаты (мультиязычные, CPU): `intfloat/multilingual-e5-small`, `intfloat/multilingual-e5-base`, `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`; опционально `BAAI/bge-m3`, если хватает памяти. Для e5 обязательно использовать префиксы `query: ` / `passage: `.
  2. `scripts/bench_embeddings.py`: на seed-данных (15–20 упражнений, 4–5 документов KB) и 12 тестовых запросах измерить: Recall@3, среднее время кодирования 100 текстов на CPU, размер модели на диске, размерность вектора.
  3. Выбрать дефолт по балансу качество/скорость (если e5-small не хуже e5-base более чем на 5 п.п. — берём small). Зафиксировать в `docs/embeddings_choice.md` таблицу результатов и решение.
  4. Заложить конфиг: `EMBEDDING_MODEL` в `.env.example`, кэш моделей HuggingFace (не коммитить).
- **Выход:** `docs/embeddings_choice.md`, скрипт бенчмарка, выбранная модель и параметры.
- **Готово, когда:** таблица результатов воспроизводима; выбор обоснован; время кодирования приемлемо для CPU-демо.

### R-1 · Embedder, чанкер и сборщик индекса (на seed)

`role:rag` · `stage:2` · `P0` · ~5 ч · нед. 1 · зависит: R-0, K-3, K-2 · блокирует: R-2, R-3

- **Как делать:**
  1. `src/gym_ai/retrieval/embedder.py`: класс `Embedder(model_name, device="cpu", batch_size=32, normalize=True)`; методы `encode_documents(texts) -> np.ndarray`, `encode_query(text) -> np.ndarray`; lazy-загрузка модели; кэш эмбеддингов по хэшу текста в `artifacts/cache/embeddings/`; для e5 — префиксы запрос/документ; L2-нормализация.
  2. `src/gym_ai/retrieval/chunker.py`:
     - KB: split по H2-секциям; секции длиннее 600 токенов делить по абзацам с overlap ~15%; текст чанка = `"{title} · {section}\n{text}"`; метаданные: `doc_id, chunk_id, title, category, goals, levels, tags`;
     - карточки упражнений: один документ на упражнение, шаблон текста: `"Упражнение: {name_ru} ({aliases}). Мышцы: {primary}; {secondary}. Оборудование: {equipment}. Паттерн: {pattern}. Сложность: {difficulty}. Техника: {technique}. Ошибки: {mistakes}. Противопоказания/нагрузка: {contraindications}."`; метаданные: `exercise_id, primary_muscles, secondary_muscles, equipment, movement_pattern, difficulty, load_tags`.
  3. `scripts/build_index.py --exercises ... --kb ... --out artifacts/index [--force]`: эмбеддинги → FAISS `IndexFlatIP` (косинус на нормализованных) → сохранить `index.faiss`, `meta.jsonl` (по строке на вектор, порядок совпадает), `manifest.json` (`embedding_model, dim, n_exercises, n_docs, n_chunks, built_at, source_hash`); идемпотентность и `--force`; печать сводки.
  4. Прогнать на `data/seed/`; smoke-проверка: запрос «жим лёжа» → карточка жима лёжа в топ-3. README модуля: как собрать индекс.
- **Выход:** `embedder.py`, `chunker.py`, `build_index.py`, seed-индекс, README модуля.
- **Готово, когда:** индекс строится одной командой на seed; smoke-поиск работает; юнит-тесты чанкера и embedder'а зелёные.

### R-2 · Eval-харнесс retrieval

`role:rag` · `stage:2` · `P0` · ~4 ч · нед. 2 · зависит: R-1, K-3 (toy queries) · блокирует: R-8

- **Как делать:**
  1. `scripts/eval_retrieval.py --index artifacts/index --queries <json> [--config ...]` — принимает golden set формата D-6 (или `data/seed/toy_queries.json`), печатает markdown-таблицу и сохраняет JSON.
  2. Реализовать в `src/gym_ai/retrieval/metrics.py`:
     - Recall@k = `|relevant ∩ top-k| / |relevant|`, macro-среднее по запросам (relevant = grade ≥ 1); отдельно по kind (exercise / knowledge) и по категориям;
     - MRR@10 = среднее `1/rank` первого релевантного в топ-10 (0, если нет);
     - nDCG@10 = `DCG/IDCG`, `DCG = Σ (2^grade − 1) / log2(rank + 1)` для rank = 1..10;
     - латентность p50/p95 поиска.
  3. Юнит-тесты метрик на вручную посчитанном примере (например, ранги релевантных 1 и 3 → RR=1; nDCG@3 считается на бумаге и сверяется).
  4. Прогнать на `toy_queries.json` с seed-индексом; убедиться, что отчёт читаемый.
- **Выход:** `eval_retrieval.py`, `metrics.py`, тесты, черновой прогон.
- **Готово, когда:** тесты метрик зелёные; скрипт работает на toy-запросах; формат вывода согласован с R-8.

### R-3 · Индекс на полных данных `data-v1.0`

`role:rag` · `stage:2` · `P0` · ~2 ч · конец нед. 2 – нед. 3 · зависит: R-1, G1 (D-2, D-4) · блокирует: R-8

- **Как делать:**
  1. Дождаться тега `data-v1.0` (handoff от DATA). Пересобрать индекс: `python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index`.
  2. Сверить `manifest.json`: `n_exercises = len(exercises.json)`; число чанков KB ≥ числа документов KB; `embedding_model` совпадает с выбранной.
  3. Выборочно прогнать 10 запросов из `retrieval_queries.json` (по 2 из категорий) и глазами проверить, что в топ-5 есть релевантные; расхождения — в issues DATA (`handoff`) или в план R-8.
  4. Замерить время и память сборки, записать в README модуля команду пересборки.
- **Выход:** индекс в `artifacts/index/` (не коммитится), `manifest.json`, заметка о времени сборки.
- **Готово, когда:** индекс собран из `data-v1.0`; манифест сходится; 10 выборочных запросов дают осмысленные результаты.

### R-4 · Dense-retriever и фильтры

`role:rag` · `stage:2` · `P0` · ~5 ч · старт в нед. 2 на seed, финал в нед. 3 · зависит: R-3, R-1, K-2 · блокирует: R-5, R-7

- **Как делать:**
  1. `src/gym_ai/retrieval/retriever.py`: класс `Retriever(index_dir, embedder, config)`; метод `search(query, k=5, filters: SearchFilters | None = None, kind: "exercise"|"knowledge"|"all" = "all") -> list[RetrievedDoc]`.
  2. Фильтры (пост-фильтрация после overfetch `min(k*10, 200)`): `kind` — по типу; `include_equipment` — оборудование упражнения подмножество разрешённого (плюс `bodyweight` всегда); `exclude_equipment` — жёстко исключить; `exclude_load_tags` — пересечение с `contraindications` пусто (жёстко); `include_muscles` — пересечение с primary ∪ secondary; `exclude_muscles` — нет пересечения с primary; `difficulty_max` — порядок beginner < intermediate < advanced; для KB — `category`, `goals`, `levels` по front-matter. Если `include_equipment` пуст, а `home_context=True` — подставить `home_basic` + `bodyweight`.
  3. Дедупликация по id сущности (для KB — по `doc_id`), оставлять лучший score. Порог `min_score` из конфига; при пустом результате — вернуть пустой список (решение о fallback — на стороне R-6/R-7).
  4. `RetrievedDoc`: заполнять `kind`, `title`, `text`, `score`, `metadata`, `source` (например, `kb/progressive_overload.md#section` или `exercises.json#id`).
  5. Тесты: фильтр по оборудованию, по мышце, исключение `knee_load`, `difficulty_max`, пустой результат, дедупликация.
- **Выход:** `retriever.py`, `SearchFilters` (схема из K-2), тесты.
- **Готово, когда:** тесты зелёные; поиск по seed и по полному индексу возвращает релевантные `RetrievedDoc`; семантика фильтров задокументирована в README модуля.

### R-5 · Гибридный поиск: BM25 + RRF + опциональный реранкер

`role:rag` · `stage:2` · `P1` · ~5 ч · старт в нед. 2 на seed · зависит: R-4 · блокирует: R-8

- **Как делать:**
  1. BM25-индекс (`rank_bm25.BM25Okapi`) по тем же текстовым единицам, что и dense (карточки упражнений и чанки KB). Токенизация: lower, regex `[а-яёa-z0-9]+`, стемминг SnowballStemmer('russian') из nltk при наличии (иначе без стемминга); кэшировать токены.
  2. RRF-слияние: `score = w_d/(60 + rank_dense) + w_b/(60 + rank_bm25)`, веса по умолчанию 1.0/1.0 (в конфиге); кандидаты обоих списков проходят фильтры R-4; дедупликация, top-k.
  3. Опциональный реранкер за флагом `RERANKER_ENABLED=false` по умолчанию: `CrossEncoder("DiTy/cross-encoder-russian-msmarco")` (или аналог), переранжировать топ-20 → топ-k; импорт ленивый, чтобы не ломать окружение без зависимости. Включать, только если R-8 покажет прирост nDCG@10 ≥3 п.п. при приемлемой латентности.
  4. `RetrievalConfig` (dataclass): `mode: dense|hybrid|hybrid_rerank`, `k`, `overfetch`, `rrf_k=60`, `w_dense`, `w_bm25`, `min_score`, `reranker_enabled`; переопределение через env.
  5. Замерить латентность p50/p95 на 20 запросах; тесты на порядок слияния RRF.
- **Выход:** гибридный режим в retriever'е, конфиг, замеры латентности.
- **Готово, когда:** режимы `dense`, `hybrid`, `hybrid_rerank` переключаются конфигом; тесты зелёные; latency зафиксирована для R-8.

### R-6 · Понимание запроса: сленг, фильтры, негации

`role:rag` · `stage:2` · `P0` · ~5 ч · нед. 3 · зависит: R-4, D-3 · блокирует: R-7, R-8

- **Как делать:**
  1. `src/gym_ai/retrieval/query_understanding.py`: `normalize(text) -> (clean_query, detected_filters: SearchFilters, meta)`.
  2. Нормализация: lower, `ё→е`; подстановка сленга по `query_terms` из `synonyms_ru.json` (сначала длинные совпадения); расширение запроса каноническими терминами (исходный текст тоже сохраняется в clean_query).
  3. Фильтры из текста:
     - мышцы («на грудь», «спина», «ноги», «плечи», «бицуха») → `include_muscles`;
     - оборудование («со штангой», «гантели», «тренажёр», «на блоке», «турник», «резинки») → `include_equipment`;
     - негации («без штанги», «не использовать штангу», «нет гантелей») → `exclude_equipment`; «без оборудования» → только `bodyweight`;
     - «дома» → `home_context=True`;
     - травмы/безопасность: «колен*» → `exclude_load_tags += knee_load`; «поясниц*»/«низ спины» → `lower_back_load`; «плеч*» + «над головой»/«жим стоя» → `shoulder_overhead`; «запяст*» → `wrist_load`; «болит»/«боль» → `meta.pain_detected=True` (не фильтр, а сигнал для агента);
     - «новичок» → `difficulty_max=beginner`; «на массу» → `goals += bulk`; «похудение/сушка» → `cut`; «сила» → тег/цель силы, если есть в KB.
  4. Слияние с явными фильтрами: явные аргументы имеют приоритет, детектированные заполняют пустые поля; `exclude_load_tags` и `exclude_equipment` из явных и детектированных объединяются (жёсткие исключения не ослабляются).
  5. Fallback в `search`: если с include-фильтрами пусто — повторить без include-фильтров, но с exclude-фильтрами; если всё ещё пусто — чистый dense без include, с exclude.
  6. Тесты: ≥25 кейсов «запрос → ожидаемые фильтры/термины/meta» (таблицей в `tests/test_query_understanding.py`).
- **Выход:** модуль понимания запроса, тесты.
- **Готово, когда:** ≥25 тестов зелёные; точность извлечения фильтров на тест-кейсах ≥80% (посчитать в тесте/отчёте); интеграция с `Retriever.search` работает.

### R-7 · Сервисный фасад retrieval для агента

`role:rag` · `stage:2` · `P0` · ~3 ч · нед. 3 · зависит: R-4, R-6, K-2 · блокирует: A-6, A-7, U-8, G2

- **Как делать:**
  1. `src/gym_ai/services/retrieval_service.py` (или модуль в `retrieval/`, подключённый в `services.py` при `USE_MOCKS=0`):
     - `find_exercises(query, filters=None, k=5) -> list[RetrievedDoc]` — нормализация запроса R-6 + поиск R-4/R-5;
     - `find_knowledge(query, filters=None, k=5) -> list[RetrievedDoc]` — только KB-чанки;
     - `substitute_exercise(exercise_id, reason, constraints=None, k=3) -> list[RetrievedDoc]`.
  2. Алгоритм `substitute_exercise`: взять исходное упражнение из `exercises.json`; `reason` → исключаемые теги нагрузки (`knee_pain → knee_load`, `lower_back_pain → lower_back_load`, `shoulder_pain → shoulder_overhead`, `wrist_pain → wrist_load`, `equipment → без ограничений по нагрузке`, `pain` — объединить с тегами из `constraints`); пул кандидатов — тот же `movement_pattern` ИЛИ ≥1 общая основная мышца; исключить исходное, исключить запрещённые теги, оборудование ⊆ доступного (из constraints, иначе из профиля); скор = `0.6 × cosine(эмбеддинг исходного, эмбеддинг кандидата) + 0.3 × jaccard(primary_muscles) + 0.1 × (то же оборудование)`; вернуть топ-k с `metadata.why` — строка на русском («та же группа мышц: квадрицепс; не нагружает колено; доступно: гантели»).
  3. Контрактные тесты: `find_exercises("упражнение на грудь без штанги", {"include_muscles": ["chest"], "exclude_equipment": ["barbell"]})` не возвращает штанговые; `substitute_exercise("barbell_back_squat", "knee_pain", ...)` не возвращает упражнения с `knee_load`; `find_knowledge("сколько белка при похудении")` возвращает `kb/nutrition/protein_fats_carbs` в топ-3.
  4. README модуля: сигнатуры, примеры входа/выхода, как поднять индекс, env-переменные.
- **Выход:** retrieval-фасад, контрактные тесты, README.
- **Готово, когда:** фасад соответствует контракту K-2; mock остаётся рабочим; тесты зелёные на полном индексе.

### R-8 · Оценка, тюнинг и тег `retrieval-v1.0`

`role:rag` · `stage:2` · `P0` · ~5 ч · нед. 3 · зависит: R-5, R-6, R-7, D-6 · блокирует: G2

- **Как делать:**
  1. Прогнать `eval_retrieval.py` на полном golden set D-6 для конфигураций: dense (k=5, k=10), hybrid, hybrid+rerank (если доступен); при необходимости — sweep размера чанка (300/600/900) с пересборкой индекса.
  2. Свести таблицу: конфиг × (Recall@5, MRR@10, nDCG@10, p50/p95 latency) + разбивка по категориям (мышцы, оборудование, сленг, безопасность, программы, питание).
  3. Выбрать итоговый конфиг (принцип: максимум nDCG@10 при приемлемой латентности и простоте); зафиксировать как дефолт в `RetrievalConfig` и `.env.example`.
  4. Целевые пороги: Recall@5 ≥ 0.80, MRR@10 ≥ 0.65, nDCG@10 ≥ 0.65. Если не достигнуты — error analysis топ-10 худших запросов, классифицировать причины (пробел в KB/переводе, баг фильтра, чанкинг, сленг) и либо починить, либо завести issues DATA с меткой `handoff`, либо зафиксировать ограничение в отчёте.
  5. `reports/retrieval_eval.md`: таблица, итоговый конфиг, выводы, ограничения, как воспроизвести, список issue на исправление данных.
  6. Поставить тег `retrieval-v1.0`; handoff-комментарий: как вызвать фасад, как пересобрать индекс, какой конфиг дефолтный.
- **Выход:** `reports/retrieval_eval.md`, итоговый конфиг, тег `retrieval-v1.0`.
- **Готово, когда:** отчёт воспроизводим одной командой; метрики посчитаны по всем категориям; конфиг зафиксирован; тег стоит; AGENT уведомлён о готовности фасада.

### R-9 · Поддержка и доработки после интеграции

`role:rag` · `stage:2` · `P1` · ~4 ч · нед. 4–5 · зависит: G2 · блокирует: G4

- **Как делать:**
  1. Чинить баги и неточности поиска, найденные в A-6/A-7/U-8 (запросы, которые агент реально шлёт: «замени присед из-за колена», «что поесть при дефиците», «упражнение на спину дома»); после правок перезапускать eval и обновлять отчёт.
  2. Производительность: дружелюбная к `st.cache_resource` ленивая инициализация (модель и индекс грузятся один раз), время холодного старта, инструкция автосборки индекса при отсутствии `artifacts/index/` (или понятная ошибка с командой).
  3. Проверить работу в офлайн-режиме (модель из локального кэша HF) и лимиты памяти на демо-машине; зафиксировать ограничения в README.
  4. Финальный README модуля: структура, команды, примеры, ограничения; убедиться, что контракт не менялся ломающим образом.
- **Выход:** исправления, обновлённый отчёт, README модуля.
- **Готово, когда:** все `handoff`-issues от AGENT/UI по retrieval закрыты; eval после правок не хуже `retrieval-v1.0`; холодный старт задокументирован.

---

## 11. Этап 3 — AGENT (неделя 4; подготовка с недели 1) · `role:agent`

**Цель этапа:** к концу недели 4 отдать `agent-v1.0`: LLM-клиент, калькуляторы, планировщик недели, движок адаптации, генератор питания, оркестратор чата и отчёт по качеству. A-0…A-3 и черновик A-4 делаются в недели 1–3 на моках/seed, не ожидая RAG и DATA. Главный принцип: все числа и решения о нагрузке — в детерминированном коде, LLM — выбор из кандидатов, формулировки и объяснения.

### A-0 · LLM-клиент, structured output и MockLLM

`role:agent` · `stage:3` · `P0` · ~5 ч · нед. 1 · зависит: K-1 · блокирует: A-3, A-7

- **Как делать:**
  1. `src/gym_ai/llm/client.py`: настройки из `.env` — `LLM_PROVIDER` (`mock|openai|ollama`), `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT=60`. Для OpenAI-совместимых API и Ollama использовать `openai.OpenAI(base_url=..., api_key=...)` (Ollama поднимает `/v1`).
  2. `generate_structured(prompt, schema: type[BaseModel], system=None, retries=2, temperature=0.2) -> BaseModel`: в system/prompt добавить JSON-схему (`schema.model_json_schema()`), требование «верни только JSON»; распарсить (снять ```-обёртку, вырезать JSON-объект), провалидировать Pydantic; при ошибке — повторить с текстом ошибки (не более `retries`), затем выбросить типизированное исключение.
  3. `LLMClient.chat(messages, temperature)` для свободного текста (ответы чата, объяснения). Логировать провайдера/модель, длительность, число токенов (если есть), не логировать ключи.
  4. `MockLLM`: детерминированные ответы из реестра фикстур по имени вызова (`planner`, `adaptation_summary`, `nutrition_note`, `chat:<intent>`); используется в тестах и демо без ключа (`LLM_PROVIDER=mock`).
  5. `docs/llm_setup.md`: как получить ключ (OpenAI/OpenRouter) или поднять Ollama (`ollama pull qwen2.5:7b-instruct`), какие переменные выставить, как проверить (`python -c ...`).
  6. Тесты: валидный JSON парсится; невалидный — 2 ретрая и понятная ошибка; MockLLM возвращает схемные объекты.
- **Выход:** `llm/client.py`, `MockLLM`, `docs/llm_setup.md`, тесты.
- **Готово, когда:** тесты с MockLLM зелёные; реальный провайдер (если есть ключ/Ollama) отвечает валидной схемой на тестовом промпте; ключи не попадают в логи и репозиторий.

### A-1 · Доменные калькуляторы профиля и КБЖУ

`role:agent` · `stage:3` · `P0` · ~5 ч · нед. 1 · зависит: K-2 · блокирует: A-3, A-8, U-2 (превью)

- **Как делать:**
  1. `src/gym_ai/domain/profile.py` и `nutrition.py`, результат — `ProfileCalculations` из K-2.
  2. Формулы:
     - `BMR = 10 × вес_кг + 6.25 × рост_см − 5 × возраст + (5 для мужчин / −161 для женщин)` (Mifflin–St Jeor);
     - `TDEE = BMR × K`, где `K`: sedentary 1.2, light 1.375, moderate 1.55, high 1.725; поправка на шаги: +0.05 при ≥10 000 шагов, −0.05 при <4 000, итог зажать в [1.2, 1.9];
     - калории: `cut = TDEE × 0.85`, но не ниже `max(BMR, 1500 муж / 1200 жен)`; `maintain = TDEE`; `bulk = TDEE × 1.10`;
     - макросы: белок 2.0 г/кг (cut) / 1.8 г/кг (maintain, bulk); жиры 0.9 г/кг (минимум 0.7); если углеводы получаются <100 г — снизить жиры до 0.7 г/кг и пересчитать; `углеводы = (калории − белок×4 − жиры×9) / 4` (не меньше 0);
     - темп: cut 0.5–1% массы в неделю (взять 0.75% по умолчанию, но не более безопасного дефицита), bulk 0.25–0.5% (0.3%); `eta_weeks = |Δвес| / недельный_темп` (для maintain — null);
     - BMI = вес / (рост_м)².
  3. Предупреждения (`warnings`): возраст <18 или >60; BMI <18.5 при cut (не опускать калории ниже поддержки/BMR, предупредить); BMI ≥30; `medical_notes` не пуст (гипертония, диабет, беременность и т.п.) — рекомендация согласовать с врачом и запрет агрессивного дефицита; при cut `target_kcal` не ниже floor (иначе поднять до floor и пересчитать темп).
  4. Тесты на фикстурах D-7 (когда появятся; до этого — на собственных примерах): мужчина 30 лет 180/85 moderate cut; женщина 28 лет 165/72 moderate cut; набор; поддержание; граничные случаи (floor, подросток, ИМТ <18.5).
- **Выход:** калькуляторы, тесты.
- **Готово, когда:** все тесты зелёные; формулы задокументированы в docstring; `calc_profile_preview` подключён в `services.py`.

### A-2 · Спецификация правил адаптации `docs/agent_rules.md`

`role:agent` · `stage:3` · `P0` · ~4 ч · нед. 1–2 · зависит: K-2 · блокирует: A-4, A-5, A-9

- **Как делать:**
  1. Описать в `docs/agent_rules.md` таблицу правил прогрессии/адаптации (единый источник истины для кода и тестов):
     - входы: `WorkoutLog` (целевые подходы/повторы/вес, фактические подходы, RPE, `done`), `Readiness` (1–5), `pain`/`pain_location`, `PlanState` (consecutive_failures, stagnant_weeks, last_e1rm, last_deload_at, last_log_at), профиль;
     - вычисляемые величины: `sets_done`, `all_sets_done`, `hit_top` (все выполненные подходы ≥ rep_max), `below_min` (есть подход < rep_min), `avg_rpe`, `max_rpe`, `e1RM = вес × (1 + повторы / 30)` (Epley), `days_since_last_log`;
     - таблица правил (приоритет сверху вниз, срабатывает первое подходящее):
       1. `pain=true` → `replace` через `substitute_exercise(reason="pain", ...)`, вес не повышать, `flags += see_doctor`, причина: «Боль в {локация}: упражнение заменено на {new}, повышение веса исключено. Если боль сохраняется — обратитесь к врачу.»
       2. Низкая готовность (`sleep_quality ≤2` или `energy ≤2` или `soreness ≥4`) → разгрузочная тренировка: вес −10%, RPE ≤7, без повышений (`decrease_weight` + note), `flags += deload_week`.
       3. `all_sets_done` и `hit_top` и `avg_rpe ≤8` → `increase_weight`: верх тела (chest, back, shoulders, biceps, triceps, forearms) +2.5 кг; низ (quads, hamstrings, glutes, calves) +5 кг; гантели +2 кг (шаг 2 кг); шаг не больше +10% текущего веса; если `target_weight_kg` пуст — `hold` с note «подобрать вес». Причина: «Все подходы на верхней границе при RPE {r}: повышаем вес {old} → {new} кг.»
       4. `all_sets_done` и не `hit_top` и `avg_rpe ≤9` → `increase_reps`: `+1` повтор к цели в пределах `rep_max` (если уже на максимуме — правило 3/5), вес тот же.
       5. `below_min` или `avg_rpe ≥9.5` → `hold`: вес и цель прежние, причина «Не все повторы / высокая нагрузка (RPE {r}): оставляем вес {w} кг, цель прежняя.»
       6. 2 неудачи подряд (consecutive_failures ≥2) или 4–6 недель с последней разгрузки → `deload`: −10% веса на неделю, RPE ≤7, `flags += deload_week`, после недели вернуться к прежнему весу; причина «Две неудачи подряд / пора на разгрузку: снижаем вес на 10% на одну неделю.»
       7. `stagnant_weeks ≥3` (e1RM и повторы не растут 3 недели) → `rotate_reps` (например, 8–12 → 5–8) или `replace` вариации через `substitute_exercise(reason="plateau")`; причина «Плато 3 недели: меняем схему {old} → {new}, чтобы дать новый стимул.»
       8. `days_since_last_log >7` (перерыв/болезнь) → возврат: −10% вес и −1 подход на первую неделю, без повышений, `flags += return_week`.
       9. Нет оборудования / запрос пользователя → `replace` через `substitute_exercise(reason="equipment"|"preference")`.
     - правило-предохранитель: если `pain=true` или сработало правило 2/6/8 — никаких повышений веса ни по одному упражнению;
     - перечислить `change_type`, шаблоны `reason`, правила обновления `PlanState` (`consecutive_failures`, `stagnant_weeks`, `last_e1rm`, `last_deload_at`, `last_log_at`).
  2. Согласовать с RAG соответствие `reason` ↔ `exclude_load_tags` для `substitute_exercise`; с DATA — что фикстуры покрывают все правила.
  3. Приложить 3 примера: вход (`WorkoutLog` + состояние) → выход (`AdaptationResult` JSON).
- **Выход:** `docs/agent_rules.md`.
- **Готово, когда:** документ отревьюен RAG и DATA; каждое правило имеет однозначное условие, действие и шаблон причины; нет противоречий с `Change.change_type` из K-2.

### A-3 · Планировщик недели на MockRetriever

`role:agent` · `stage:3` · `P0` · ~6 ч · нед. 2 · зависит: A-0, A-1, K-3, контракт retrieval (mock) · блокирует: A-4, A-6, U-3

- **Как делать:**
  1. `src/gym_ai/agent/planner.py`: функция `generate_plan_options(profile) -> list[WeekPlan]`; retrieval передаётся через Protocol (`find_exercises`) — в тестах `MockRetriever` на seed, в проде реальный фасад (A-6).
  2. Детерминированный выбор сплита по `days_per_week` и `experience`:
     - 2 дня — Full Body A/B; 3 дня — Full Body A/B/C (beginner) или Upper/Lower/Full (intermediate+); 4 дня — Upper/Lower ×2; 5 дней — Upper/Lower/Push/Pull/Legs; 6 дней — PPL ×2;
     - ограничения: beginner — не более 3 дней (если выбрано больше — предупреждение в `summary` и рекомендация, план строится на выбранные дни с пометкой), intermediate 3–5, advanced 4–6.
  3. Шаблоны слотов дня (паттерн + фокус-мышцы): например, Full Body A: squat, horizontal_push, horizontal_pull, hinge, vertical_push, core; Upper: horizontal_push, vertical_pull, vertical_push, horizontal_pull, biceps, triceps, shoulders_side; Lower: squat, hinge, lunge, hamstrings isolation или hip thrust, calves, core; Push: horizontal_push, vertical_push, chest isolation, shoulders_side, triceps ×2; Pull: vertical_pull, horizontal_pull, shoulders_rear, biceps ×2, lower_back; Legs: squat, hinge, unilateral, quads isolation, hamstrings isolation, calves, core.
  4. Для каждого слота: `find_exercises(query="<название слота> <цель>", filters={include_muscles, include_equipment=profile.equipment, exclude_load_tags=из травм, difficulty_max=уровень+1, home_context=(place=="home")}, k=5)`; взять до 5 кандидатов (id, name, мышцы, оборудование, technique_short).
  5. Таблица объёма/повторов: подходов 3–4 (базовые 3–5); повторы: cut 10–15, maintain 8–12, bulk 6–12 (изоляция 8–12); отдых: базовые 120–180 с, изоляция 60–90 с; RIR: beginner 3–4, intermediate 2–3, advanced 1–3, первая неделя всегда 3–4; недельный объём на мышцу (мягкий ориентир): beginner 8–12, intermediate 12–18, advanced 16–22 подходов.
  6. Три варианта: `conservative` (объём ×0.8, RIR +1, сложность ≤ уровня), `balanced`, `intense` (объём ×1.15, RIR −1, +1 изолирующее). Варианты можно получать как параметры генерации, а не три отдельных вызова LLM, если LLM-вызов дорогой.
  7. Вызов LLM (`generate_structured(..., WeekPlan)`): в промпт — сводка профиля, кандидаты по слотам, спецификация объёма/повторов/RIR/отдыха, 2–4 сниппета из `find_knowledge` (принципы сплита/прогрессии/питания); требование: использовать только id из кандидатов, вернуть строгий JSON. Промпты — в `src/gym_ai/agent/prompts/planner_system.md`, `planner_user.md`.
  8. Детерминированные валидаторы после LLM: Pydantic; все `exercise_id` ∈ кандидаты; нет упражнений с запрещёнными `load_tags`; оборудование ⊆ профиля (bodyweight всегда); 4–8 упражнений в дне; нет дублей в дне; покрытие базовых паттернов для сплита; недельный объём на мышцу в [6, 24]; если валидация упала — один repair-вызов LLM с перечнем ошибок, затем детерминированный fallback-билдер (слот → лучший кандидат, объём по таблице, техника из карточки).
  9. Первая неделя: `target_weight_kg = null`, `note`: «Подберите вес так, чтобы в запасе оставалось 3–4 повтора (RIR 3–4)»; в `rationale` — 2–4 предложения, почему такой сплит/объём; `citations` — id использованных KB-документов.
  10. Тесты: ≥3 профиля из фикстур (после G1) или seed; проверка валидаторов, fallback-билдера (LLM=mock), отсутствия запрещённых упражнений.
- **Выход:** `planner.py`, промпты, тесты.
- **Готово, когда:** для 3+ профилей генерируются 3 валидных варианта `WeekPlan`; fallback работает без LLM; тесты зелёные.

### A-4 · Движок адаптации

`role:agent` · `stage:3` · `P0` · ~6 ч · старт в нед. 2, финал в нед. 3 · зависит: A-1, A-2, A-3, D-7 · блокирует: A-5, A-6, A-9, U-4

- **Как делать:**
  1. `src/gym_ai/agent/adaptation.py`: `adapt(log: WorkoutLog, plan: WeekPlan, state: PlanState, profile: UserProfile, retrieval) -> AdaptationResult`. Реализовать правила из `docs/agent_rules.md` (A-2) на чистом Python без LLM; каждое правило — отдельная функция с явным условием, возвращающая `Change` или `None`; приоритет и предохранители — строго по документу.
  2. Анализ лога: по каждому упражнению `sets_done`, `all_sets_done`, `hit_top`, `below_min`, `avg_rpe`, `max_rpe`, `e1rm`; учесть `target_weight_kg is None` (первая тренировка → `hold` с note «подобрать вес» и сохранение фактического рабочего веса в `PlanState.last_weight_kg`).
  3. Применение изменений к `next_day`: скопировать следующий день плана, заменить упражнения/веса/повторы/подходы согласно `changes`; если правило влияет на всю неделю (deload, return, pain по паттерну) — пересчитать остаток недели; для `replace` — вызвать `substitute_exercise` и взять лучшего кандидата (при пустом списке — `hold` + note).
  4. Обновление `PlanState`: `consecutive_failures` (+1 при неудаче, 0 при успехе), `stagnant_weeks` (сравнение e1RM с `last_e1rm`), `last_e1rm`, `last_weight_kg`, `last_deload_at`, `last_log_at`.
  5. `summary`: шаблонный текст на русском из списка `changes` (без LLM); опционально — переформулировать через LLM с опорой на `changes` и 1–2 KB-сниппета, но при ошибке LLM использовать шаблон. `citations` — id KB-документов.
  6. Тесты на всех 9 сценариях D-7 (`pytest`): для `l01` проверить точные числа (+2.5 верх / +5 низ, cap +10%); `l03`, `l04` → `hold`; `l05` → нет `knee_load`, флаг `see_doctor`; `l06` → −10%, `deload_week`; `l07` → возврат; `l08` → deload по упражнению; `l09` → `rotate_reps`/`replace`. До появления фикстур — тесты на собственных мини-примерах.
- **Выход:** `adaptation.py`, тесты на сценариях.
- **Готово, когда:** все сценарии D-7 проходят как pytest; ни одно правило не повышает вес при боли/низкой готовности/разгрузке/возврате; каждое изменение имеет непустой `reason`; `PlanState` обновляется корректно.

### A-5 · Особые случаи: пауза, болезнь, плато, боль

`role:agent` · `stage:3` · `P1` · ~3 ч · нед. 3 · зависит: A-4 · блокирует: A-7, A-9

- **Как делать:**
  1. Реализовать и покрыть тестами функции для случаев, которые приходят не только из лога, но и из чата/состояния:
     - возврат после перерыва/болезни (`apply_return_protocol(plan, state, days_gap)`): −10% вес, −1 подход на первую неделю, без повышений, `flags += return_week`; для перерыва 1–2 недели; при >3 недель — рекомендация начать с 2 тренировок в неделю (отразить в `summary`);
     - пропущенная тренировка без перерыва: не дублировать день, сдвинуть оставшиеся дни недели, без изменения весов;
     - плато (`detect_plateau`): 3 недели без роста e1RM/повторов → `rotate_reps` (например, 8–12 → 5–8) или `replace` вариации; не срабатывать повторно чаще раза в 3 недели;
     - боль: `pain=true` → замена без повышения + `see_doctor`; если та же локация боли повторяется в 2 логах подряд — в `summary` явная рекомендация обратиться к врачу и не тренировать эту зону.
  2. Тесты на каждый кейс (расширить фикстуры/локальные тесты); зафиксировать правила в `docs/agent_rules.md` (дополнить раздел «Особые случаи»).
- **Выход:** функции особых случаев, тесты, дополненный `docs/agent_rules.md`.
- **Готово, когда:** тесты на все кейсы зелёные; поведение однозначно и не конфликтует с A-4.

### A-6 · Планировщик с реальным retrieval

`role:agent` · `stage:3` · `P0` · ~4 ч · нед. 4 · зависит: A-3, R-7, G2 · блокирует: A-7, A-9, G3

- **Как делать:**
  1. Переключить планировщик с `MockRetriever` на реальный `RetrievalService` (через `services.py`, `USE_MOCKS=0`), не меняя логику A-3.
  2. В промпт передавать реальные карточки кандидатов и 2–4 KB-сниппета с id; жёстко валидировать: все `exercise_id` ∈ объединению кандидатов всех слотов (или каталогу, если LLM переставил упражнение между днями одного паттерна) и каталогу; иначе repair → fallback.
  3. Прогнать 5 профилей из фикстур: проверить валидность, покрытие мышц, отсутствие запрещённых упражнений (травмы), соответствие оборудования (дом/зал), наличие `rationale` и `citations`; замерить латентность (retrieval + LLM) и число repair/fallback.
  4. Тест с реальным индексом помечать `@pytest.mark.slow`; быстрые тесты — на моках. Убедиться, что при недоступном LLM (mock/ошибка) включается детерминированный fallback.
- **Выход:** интеграция планировщика, тесты на реальном retrieval, замеры.
- **Готово, когда:** ≥95% прогонов на 5 профилях дают валидный план без fallback (или fallback осознан и описан); 100% планов без запрещённых упражнений; латентность зафиксирована.

### A-7 · Оркестратор и чат-агент

`role:agent` · `stage:3` · `P1` · ~6 ч · старт в нед. 3, финал в нед. 4 · зависит: A-3, A-4, A-5, R-7 · блокирует: A-9, U-7, U-8

- **Как делать:**
  1. `src/gym_ai/agent/orchestrator.py`: `handle_message(user_id, text) -> AgentReply`; инструменты (каждый — функция, возвращающая JSON-сериализуемый результат): `get_profile`, `get_active_plan`, `generate_plan_options`, `adapt_workout`, `apply_return_protocol`, `find_exercises`, `substitute_exercise`, `find_knowledge`, `calc_nutrition`, `generate_nutrition_plan`, `swap_meal`, `get_progress`, `get_history`.
  2. Маршрутизация интентов: сначала быстрые правила по ключевым словам/регуляркам, при неуверенности — LLM-классификация в фиксированный enum. Таблица:
     - `substitute` («замени…», «нет штанги/тренажёра», «не могу делать…») → `substitute_exercise` + обновить следующий день плана;
     - `pain` («болит колено/поясница/плечо», «боль после тренировки») → `substitute_exercise(reason="pain")` + флаг `see_doctor` + предупреждение в ответе;
     - `missed` («заболел», «пропустил неделю», «был перерыв») → `apply_return_protocol` + обновление плана;
     - `explain` («почему +2.5 кг?», «зачем это упражнение?», «почему такая программа?») → последние `AdaptationResult.changes` / `rationale` + `find_knowledge` → ответ с цитатами;
     - `progress` («как прогресс?», «какие результаты?») → `get_progress` → краткая сводка;
     - `nutrition` («пересмотри питание», «замени обед», «сколько калорий?») → `generate_nutrition_plan` / `swap_meal` / `calc_nutrition`;
     - `replan` («поменяй программу», «хочу 4 дня») → при необходимости обновить профиль (через явное подтверждение) → `generate_plan_options`;
     - `help` («привет», «что умеешь?») → краткая справка;
     - `fallback` → `find_knowledge` топ-3 → ответ с цитатами; если ничего нет — честное «не понял, вот что умею».
  3. Разделение ролей: изменения состояния (плана, лога, питания) выполняют **инструменты детерминированно**; LLM только выбирает интент/инструмент и формулирует текст ответа по результатам инструментов (grounded), не придумывая упражнения вне каталога и не меняя числа. Каждое действие попадает в `AgentReply.actions` (`{"tool": "...", "summary": "..."}`), источники — в `citations`.
  4. Guardrails (в системном промпте и в коде): не медицинский совет и не диагностика; красные флаги («острая боль», «травма», «грудная боль», «головокружение», «беременность») → рекомендация обратиться к врачу; не опускать калории ниже floor из A-1; не назначать отказные подходы новичкам; не повышать вес при боли/низкой готовности; id упражнений только из каталога; максимум +2 шага повышения веса за один ответ.
  5. История чата сохраняется через storage-репозиторий (контракт U-1; до его готовности — в памяти/JSON по тому же интерфейсу); логировать шаги агента (интент, инструменты, длительность) без секретов.
  6. Тесты: ≥15 сообщений на MockLLM — проверка интента, вызванных инструментов, наличия `actions`, сохранения состояния (замена в плане, сдвиг недели), отсутствия запрещённых действий в guardrail-кейсах.
- **Выход:** `orchestrator.py`, таблица интентов, тесты.
- **Готово, когда:** 8–10 ключевых сценариев работают end-to-end на моках; guardrail-тесты 100% (0 нарушений); агент не выдумывает упражнения вне каталога.

### A-8 · Генератор плана питания

`role:agent` · `stage:3` · `P1` · ~5 ч · нед. 4 · зависит: A-1, D-5, D-4, R-7 · блокирует: A-9, U-5

- **Как делать:**
  1. `src/gym_ai/agent/nutrition.py`: `build_nutrition_plan(profile, retrieval) -> NutritionPlan`; цели КБЖУ из A-1.
  2. Подбор меню: отфильтровать `meals.json` по тегам диет профиля (`dietary`) и исключить блюда, содержащие `disliked_products` (подстрока по ингредиентам/названию). Слоты дня: завтрак 25% калорий, обед 35%, ужин 30%, перекус(и) 10%. Для каждого слота подобрать блюдо своего `meal_type` так, чтобы суммарные КБЖУ дня были в пределах ±10% от цели по калориям и ±15% по белку: жадный перебор + 100 рестартов со случайным выбором (seed фиксирован для детерминизма), выбор лучшего по ошибке. Если при ограничениях не укладываемся — взять ближайший вариант и добавить `notes` с пояснением и рекомендацией (например, «добавьте порцию белка»).
  3. Неделя: 7 дней, ротация 3–5 вариантов на слот, без повтора одного блюда два дня подряд; `swap_meal(user_id, day_index, meal_index)` — альтернатива того же `meal_type` в пределах ±15% калорий слота, не из `disliked_products`, не повторяющая блюда дня.
  4. Текстовая часть: 3–5 предложений «как придерживаться» + `citations` из `find_knowledge` (дефицит/профицит, белок, гидратация) через LLM (grounded) или шаблон при недоступности LLM; дисклеймер: «Это общие рекомендации, не медицинская диета; при хронических заболеваниях согласуйте с врачом».
  5. Тесты: для профилей p01, p03, p05, p07 (вегетарианка/без лактозы) — КБЖУ в пределах ±10%, ограничения соблюдены 100%, `swap_meal` не ломает ограничения; при `medical_notes` — дисклеймер и нет агрессивного дефицита.
- **Выход:** `nutrition.py`, тесты.
- **Готово, когда:** тесты зелёные; планы дня/недели валидны по схеме; ограничения фикстур соблюдены; есть детерминированный fallback без LLM.

### A-9 · Оценка агента, отчёт и тег `agent-v1.0`

`role:agent` · `stage:3` · `P0` · ~4 ч · нед. 4 · зависит: A-4, A-5, A-6, A-7, A-8, D-7 · блокирует: G3

- **Как делать:**
  1. `scripts/eval_agent.py` (режим `--mock` для быстрого прогона и `--real` для реального LLM/retrieval):
     - планировщик: 10 профилей → метрики: доля валидных по схеме планов, доля прошедших constraint-валидаторы (100% цель), покрытие мышечных групп, доля упражнений из кандидатов, число fallback/repair;
     - адаптация: 9 сценариев D-7 → доля выполненных ожидаемых свойств из `expected.md` (сверка по правилам, не по тексту), точные числа для l01/l06/l07;
     - оркестратор: 15 сообщений → точность интента, доля ответов с корректными `actions`, число нарушений guardrails (цель 0), доля ответов с `citations` там, где они нужны;
     - питание: 10 профилей → ошибка КБЖУ (цель ≤10% в ≥95%), соблюдение ограничений (100%).
  2. Опционально LLM-as-judge (1–5) по рубрике «безопасность, соответствие цели, соблюдение ограничений, объяснимость» с фиксированным промптом судьи; результаты — отдельной таблицей.
  3. `reports/agent_eval.md`: таблицы по блокам, пороги, фактические значения, выводы, известные ограничения, как воспроизвести (`LLM_PROVIDER=mock python scripts/eval_agent.py`).
  4. Убедиться, что eval не требует платного ключа для базового прогона (mock + реальный retrieval). Поставить тег `agent-v1.0`; handoff-комментарий: как вызвать `ask_agent`, `generate_plan_options`, `submit_workout`, `generate_nutrition_plan`; какие env нужны.
- **Выход:** `eval_agent.py`, `reports/agent_eval.md`, тег `agent-v1.0`.
- **Готово, когда:** отчёт воспроизводим; пороги достигнуты (JSON ≥98% с учётом retry/fallback, constraints 100%, guardrails 0, сценарии адаптации 100%); тег стоит; UI уведомлён.

### A-10 · Поддержка и доработки после интеграции с UI

`role:agent` · `stage:3` · `P1` · ~4 ч · нед. 5 · зависит: G3 · блокирует: U-8, S-1

- **Как делать:**
  1. Исправить баги и шероховатости, найденные при интеграции UI (U-8): формулировки `reason`, отсутствующие поля, медленные вызовы, ошибки LLM — с fallback на шаблоны.
  2. Проверить, что все изменения состояния приходят из UI корректно (логи, выбор плана, замена блюда, сообщения чата) и отражаются в `PlanState`/истории.
  3. При необходимости добавить обратно совместимые удобные методы в `services.py` (без ломки контракта), закрыть `handoff`-issues от UI.
  4. Повторно прогнать `eval_agent.py` (mock и real), обновить отчёт, если менялись правила/промпты.
- **Выход:** исправления, обновлённый отчёт при изменениях.
- **Готово, когда:** все `handoff`-issues от UI закрыты; e2e-сценарий U-8 проходит без обходных путей; отчёт актуален.

---

## 12. Этап 4 — UI (неделя 5; экраны на моках с недели 1) · `role:ui`

**Цель этапа:** к концу недели 5 отдать `ui-v1.0`: полностью рабочее Streamlit-приложение, интегрированное с реальными сервисами, с e2e-сценарием, деплоем и README. Экраны U-0…U-7 делаются на моках параллельно с DATA/RAG/AGENT и не ждут их; U-8 — единственная задача, которая садится на `agent-v1.0`.

### U-0 · Каркас Streamlit, навигация, тема, общие компоненты

`role:ui` · `stage:4` · `P0` · ~4 ч · нед. 1 · зависит: K-1 · блокирует: U-1…U-7

- **Как делать:**
  1. `src/gym_ai/ui/app.py` + `st.navigation`/`st.Page` (Streamlit ≥1.36): разделы «Онбординг», «Программа», «Тренировка», «Питание», «Прогресс», «Чат». Точка входа для запуска: `streamlit run src/gym_ai/ui/app.py`.
  2. `.streamlit/config.toml`: тема (primaryColor, шрифт), `server.headless=true` для деплоя; русские подписи; favicon и название.
  3. `src/gym_ai/ui/state.py`: ключи `st.session_state` (`user_id`, `profile_complete`, `active_plan_id`, `pending_adaptation`, `chat_pending`), хелперы навигации и guard'ы (нельзя открыть «Тренировку» без профиля/плана — редирект на онбординг с пояснением).
  4. `src/gym_ai/ui/components.py`: `metric_card`, `exercise_card` (название, подходы×повторы, отдых, RIR, техника в expander), `change_card` (бейдж изменения, было → стало, причина), `empty_state`, `error_state` (с кнопкой «Повторить»), `disclaimer`, `loading_block`. Единый стиль отступов и заголовков.
  5. Баннер режима: если `USE_MOCKS=1` — «Демо-режим: данные-заглушки».
  6. Страницы-заглушки для всех разделов, чтобы навигация работала с первого дня.
- **Выход:** `app.py`, `state.py`, `components.py`, `config.toml`, заглушки страниц.
- **Готово, когда:** приложение запускается; все разделы открываются; guard'ы работают; навигация и баннер демо-режима видны.

### U-1 · Storage: SQLite, репозиторий, seed демо-пользователя

`role:ui` · `stage:4` · `P0` · ~5 ч · нед. 1 · зависит: K-2, K-3 · блокирует: U-2…U-7

- **Как делать:**
  1. `src/gym_ai/storage/db.py` и `repository.py`: SQLite-файл `data/app.db` (путь из env, в `.gitignore`); таблицы: `profiles`, `plans`, `active_plans`, `plan_states`, `workout_logs`, `adaptation_results`, `nutrition_plans`, `chat_messages`, `body_weights`; `init_db()` создаёт схему идемпотентно.
  2. CRUD-методы под контракт `services.py` (get/save профиля, планы, активный план, состояние плана, логи, результаты адаптации, питание, сообщения чата, вес тела). Хранить JSON-поля в TEXT (`model_dump_json`) и доставать через Pydantic; никаких «сырых» dict в UI.
  3. `scripts/seed_demo.py`: создаёт демо-пользователя (`user_id="demo"`): профиль из фикстуры (после G1; до этого — из seed), активный план, 3 недели истории (логи, результаты адаптации, записи веса, пара сообщений чата), чтобы дашборд и адаптация были не пустыми на демо. Флаг `--reset`; идемпотентность.
  4. Тесты: сохранение/чтение всех сущностей, перезапуск (новое соединение видит данные), seed создаёт ожидаемые записи.
- **Выход:** `storage/`, `seed_demo.py`, тесты.
- **Готово, когда:** данные переживают перезапуск приложения; seed выполняется одной командой; тесты зелёные; UI не обращается к storage напрямую (только через `services.py`).

### U-2 · Онбординг-визард профиля

`role:ui` · `stage:4` · `P0` · ~6 ч · нед. 2 · зависит: U-0, U-1, K-2 (mock) · блокирует: U-3, U-5, U-8

- **Как делать:**
  1. Многошаговая форма (`st.form`/`st.session_state`): шаг 1 — пол, возраст, рост, вес; шаг 2 — цель (похудение/поддержание/набор), опыт, дней в неделю (2–6), место (зал/дом) и оборудование (мультиселект с пресетами «зал» и «дом»); шаг 3 — травмы и медицинские заметки (мультиселект + текст), сон (ч), шаги в день, уровень активности; шаг 4 — пищевые ограничения (вегетарианство, веганство, без лактозы, без глютена, халяль), нелюбимые продукты; шаг 5 — проверка и подтверждение.
  2. Валидация диапазонов (возраст 14–90, рост 120–230, вес 35–300, сон 4–10, шаги 0–30000, дни 2–6), обязательные поля, понятные сообщения об ошибках; подсказки под полями; прогресс-бар по шагам.
  3. На шаге подтверждения — вызов `services.calc_profile_preview(profile)`: BMI, BMR, TDEE, целевые калории, БЖУ, ожидаемый темп, ETA, предупреждения (A-1); при наличии предупреждений — выделенный блок. Пока реальный A-1 не готов — mock по контракту.
  4. Сохранение через `services.save_profile`; переход на «Программу». Редактирование профиля из настроек/шапки с пересчётом превью (без потери активного плана; при смене цели/дней предложить пересобрать программу).
  5. Пустые/ошибочные состояния, кнопки «Назад/Далее», сохранение черновика в `session_state` при переходах.
- **Выход:** страница онбординга, форма редактирования, тесты логики валидации/превью (где возможно).
- **Готово, когда:** визард с нуля сохраняет валидный профиль; некорректный ввод не пропускается; превью считается; профиль редактируется; на моках и с реальным `calc_profile_preview` экран работает одинаково.

### U-3 · Экран выбора недельной программы

`role:ui` · `stage:4` · `P0` · ~5 ч · нед. 2 · зависит: U-2 · блокирует: U-4

- **Как делать:**
  1. Страница «Программа»: если активного плана нет — кнопка «Составить программу» → `services.generate_plan_options(user_id)` со спиннером («Агент подбирает упражнения…»); ошибка → `error_state` с «Повторить»; таймаут не роняет приложение.
  2. 3 карточки/таба вариантов (`conservative`, `balanced`, `intense`): название, сплит, дни в неделю, фокус, превью дней (упражнения, подходы×повторы, отдых, RIR), `rationale` (почему так), `citations` (источники KB в expander).
  3. Сравнение вариантов (краткая таблица: дни, упражнений в день, объём, RIR), выбор → `services.set_active_plan(user_id, plan_id)` → переход на «Тренировку»; если активный план уже есть — показать его неделю по дням + кнопку «Пересобрать программу» (с предупреждением, что прогресс по текущему плану сохранится в истории).
  4. На моках работает с первого дня; после G3 — с реальным планировщиком (проверка в U-8).
- **Выход:** страница выбора и просмотра плана.
- **Готово, когда:** выбор сохраняется и открывает тренировку; 3 варианта отображаются со всеми полями; ошибки/повтор работают; на моках и на реальном планировщике экран не меняется.

### U-4 · Экран тренировки, логирование, экран адаптации

`role:ui` · `stage:4` · `P0` · ~8 ч · старт в нед. 2, финал в нед. 3 · зависит: U-3 · блокирует: U-6, U-8

- **Как делать:**
  1. Страница «Тренировка» → «Сегодня»: `services.get_today_workout(user_id)`; заголовок дня (сплит, фокус, оценка времени); карточки упражнений: название, подходы × диапазон повторов, целевой вес (если есть), отдых, RIR, техника в expander, заметка.
  2. Ввод по каждому подходу: вес (кг, числовой ввод, шаг 0.5/1), повторы (int), RPE (селект 6–10, опционально), чекбокс «выполнен»; кнопки «+ подход» / «удалить подход»; валидация: для выполненных подходов вес ≥0 и повторы ≥1, вес не больше 2× массы тела без предупреждения (мягкая подсказка).
  3. Блок самочувствия: сон 1–5, крепатура 1–5, энергия 1–5, стресс 1–5; чекбокс «была боль» + выбор локации (колено, поясница, плечо, локоть, запястье, голеностоп, другое) + комментарий; общая заметка к тренировке и длительность (опционально).
  4. Кнопка «Завершить тренировку»: собрать `WorkoutLog` (id, user_id, plan_id, day_index, дата, entries с целевыми и фактическими данными, readiness, note) → `services.submit_workout(log)` со спиннером; сохранить `AdaptationResult` в `session_state` и открыть экран адаптации; защита от двойного нажатия/повторной отправки.
  5. Экран адаптации: баннер «Следующая тренировка обновлена»; карточки изменений (`change_card`): упражнение, бейдж (Вес ↑ +2.5 кг / +1 повтор / Удержание / Замена / Разгрузка / Возврат), было → стало, причина; блок флагов (`see_doctor` — красным, `deload_week`, `return_week`); превью следующей тренировки; кнопка «Понятно». Если изменений нет — сообщение «Оставляем план без изменений» + причины.
  6. История тренировок (список/таблица: дата, день, объём, длительность, ссылка на детали/адаптацию) — можно отдельной вкладкой на странице «Тренировка».
  7. Работает на моках (U-4 сдаётся до готовности A-4), затем проверяется на реальном движке в U-8.
- **Выход:** страницы «Тренировка», «Сегодня», экран адаптации, история.
- **Готово, когда:** цикл «выбрать план → открыть тренировку → ввести все подходы → завершить → увидеть изменения с причинами → увидеть следующую тренировку» проходит на моках; валидация ввода работает; нет падений при пустой истории.

### U-5 · Экран питания

`role:ui` · `stage:4` · `P1` · ~5 ч · нед. 3 · зависит: U-2, U-1, A-8 (mock) · блокирует: U-8

- **Как делать:**
  1. Страница «Питание»: если плана нет — кнопка «Составить план питания» → `services.generate_nutrition_plan(user_id)`; показать цели: калории, белок/жиры/углеводы, BMR/TDEE, пояснение по темпу; прогресс-бары/кольца КБЖУ (цель vs меню дня).
  2. Меню: переключатель «День 1…7» (или сегодняшний день по умолчанию); карточки приёмов пищи: название, КБЖУ, ингредиенты (граммовки), время приготовления, теги; итог дня; кнопка «Заменить блюдо» → `services.swap_meal(user_id, day_index, meal_index)` с обновлением экрана; защита от повтора того же блюда.
  3. Смена цели (похудение/поддержание/набор): при подтверждении обновить профиль и пересобрать план питания (с предупреждением, что меню изменится); дисклеймер про медицинские ограничения и беременность/хронические болезни — на видном месте.
  4. Состояния загрузки/ошибок/пустых данных; на моках с первого дня, после G3 — на реальном A-8 (проверка в U-8).
- **Выход:** страница питания.
- **Готово, когда:** цели и меню отображаются из фасада; замена блюда работает и сохраняется; смена цели пересчитывает цели; ограничения профиля видны в меню; дисклеймер на месте.

### U-6 · Дашборд прогресса

`role:ui` · `stage:4` · `P1` · ~5 ч · нед. 3 · зависит: U-4, U-1 · блокирует: U-10

- **Как делать:**
  1. Страница «Прогресс»: `services.get_progress(user_id)` + `get_history(user_id)`. Виджеты:
     - вес тела: форма «Записать вес» (`services.add_body_weight`) + график динамики (Plotly), цель/тренд;
     - недельный объём нагрузки: сумма `вес × повторы` по неделям (столбцы);
     - посещаемость: выполнено тренировок / запланировано по неделям;
     - личные рекорды: таблица e1RM (Epley) по ключевым упражнениям, лучшие подходы;
     - готовность: средний сон/энергия/крепатура по неделям (линии);
     - недельная сводка от агента (текст из `ProgressSummary.summary` или шаблон по данным).
  2. Пустые состояния (нет данных → подсказка, что нужно сделать), корректная работа при 1 записи, формат дат и единиц.
  3. Графики не должны тормозить на 100+ точках; кэшировать агрегаты в `@st.cache_data` с ключом user_id/версии данных.
- **Выход:** страница прогресса, компоненты графиков.
- **Готово, когда:** все графики строятся из реальных логов и seed-истории; пустые состояния и 1 запись не ломают экран; цифры совпадают с ручным пересчётом на seed-данных.

### U-7 · Чат с агентом

`role:ui` · `stage:4` · `P1` · ~5 ч · нед. 4 · зависит: U-1, U-0, A-7 (mock) · блокирует: U-8

- **Как делать:**
  1. Страница «Чат»: `st.chat_message` + `st.chat_input`; история из storage (по user_id); автоскролл к последнему сообщению; приветственное сообщение с тем, что умеет агент.
  2. Кнопки-подсказки: «Замени присед из-за колена», «Заболел на неделю», «Почему изменился вес?», «Пересмотри питание», «Какой у меня прогресс?».
  3. Отправка: `services.ask_agent(user_id, text)` со спиннером «Агент думает…», блокировкой ввода на время запроса; отображение ответа: текст, затем компактный блок «Действия» (`AgentReply.actions`: что изменено), затем expander «Источники» с цитатами `RetrievedDoc` (заголовок + сниппет); если `updated_entities` меняют план/питание — сбросить кэш данных/перечитать их, чтобы следующие экраны показали изменения.
  4. Ошибки/таймауты: сообщение в чате «Не получилось получить ответ, попробуйте ещё раз» + кнопка «Повторить», без потери истории пользователя.
  5. Сохранение диалога в storage; ограничение длины отображаемой истории (например, последние 50 сообщений) с возможностью «показать раньше».
- **Выход:** страница чата.
- **Готово, когда:** диалог сохраняется между перезапусками; действия и источники отображаются; сценарии-подсказки проходят на моке; ошибки не роняют приложение.

### U-8 · Интеграция реальных сервисов и переключение mock/real

`role:ui` · `stage:4` · `P0` · ~6 ч · нед. 5 · зависит: U-2…U-7, G3 (`agent-v1.0`) · блокирует: U-9, G4

- **Как делать:**
  1. Переключить приложение в real-режим (`USE_MOCKS=0`): подключить реальные `RetrievalService`, планировщик, адаптацию, питание, оркестратор, калькуляторы. Убедиться, что UI не импортирует внутренности модулей — только `services.py`.
  2. Кэширование тяжёлого: `@st.cache_resource` для инициализации сервисов/эмбеддера/индекса (один раз на процесс), `@st.cache_data` для справочных данных; показать спиннер при первом холодном старте; предусмотреть понятную ошибку, если индекс не собран или LLM недоступен (с командой для исправления), и fallback на mock-режим по явному переключателю.
  3. Прогнать в real-режиме все сценарии: онбординг → превью КБЖУ; генерация 3 вариантов → выбор; первая тренировка (подбор веса) → лог → адаптация на следующую; сценарий с болью в колене и низкой готовностью; питание и замена блюда; чат (замена упражнения, болезнь, объяснение, прогресс); дашборд. Каждое расхождение с контрактом — issue владельцу с меткой `handoff` (не править чужой код самому).
  4. Проверить, что demo-seed из U-1 работает в real-режиме (активный план, история, веса) и дашборд не пустой.
  5. Зафиксировать в README переменные окружения для real-режима (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `EMBEDDING_MODEL`, `USE_MOCKS=0`) и команды сборки индекса/сида.
- **Выход:** интегрированное приложение, список закрытых `handoff`-issues.
- **Готово, когда:** e2e-сценарий из раздела 14 проходит в real-режиме; mock-режим остаётся рабочим (для демо без ключей); холодный старт не превышает разумного времени (зафиксировать в README); все `handoff`-issues по интеграции закрыты.

### U-9 · E2E smoke-тест, деплой и README

`role:ui` · `stage:4` · `P0` · ~5 ч · нед. 5 · зависит: U-8 · блокирует: G4

- **Как делать:**
  1. Smoke-тест: `tests/test_app_smoke.py` на `streamlit.testing.v1.AppTest` (запуск основных страниц на моках/с seed без падений) и/или сценарный ручной e2e по шагам раздела 14; результат зафиксировать в `docs/e2e_checklist.md`.
  2. Деплой на Streamlit Community Cloud: entrypoint `src/gym_ai/ui/app.py`; secrets (`LLM_*`); решение по индексу: автосборка при первом старте (со спиннером) или загрузка готового артефакта — выбрать по времени холодного старта и лимитам памяти; выбранный вариант записать в README.
  3. README (финальный): что это, возможности, скриншоты, архитектура (ссылка на `docs/architecture.md`), стек, установка, `.env`, сборка индекса, сид демо, запуск, деплой, ссылка на приложение, известные ограничения и дисклеймер.
  4. Проверить сценарий «клонировал → установил → собрал индекс → засидил демо → запустил» в чистом venv и записать фактические команды.
- **Выход:** smoke-тест, `docs/e2e_checklist.md`, README, ссылка на деплой.
- **Готово, когда:** `streamlit run` поднимает приложение с нуля по README; smoke-тест зелёный; деплой доступен по ссылке; e2e-сценарий пройден и отмечен в чек-листе; тег `ui-v1.0`.

### U-10 · UX-полировка и финальный QA

`role:ui` · `stage:4` · `P2` · ~3 ч · нед. 5–6 · зависит: U-9, U-6 · блокирует: G5

- **Как делать:**
  1. Мобильная/узкая вёрстка (`st.columns`/контейнеры, чтобы карточки не разъезжались), единые тексты и подсказки, корректные русские формулировки, favicon/название, тёмная/светлая тема (проверить контраст).
  2. Дисклеймеры: в питании, при боли/травмах, в чате; аккуратные состояния загрузки и пустые состояния на всех страницах.
  3. Финальный QA-прогон e2e-чек-листа (раздел 14) в real-режиме; чек-лист доступности (подписи полей, фокус, читаемость); исправить мелочи, найденные на демо-прогоне.
  4. Проверить, что демо укладывается в 5–7 минут и не зависит от платных ключей (mock-режим как страховка).
- **Выход:** полировка, закрытый QA-чек-лист, тег `ui-v1.0`.
- **Готово, когда:** внутренний демо-прогон проходит без «сырых» экранов; все замечания QA закрыты или заведены как P2 с обоснованием.

---

## 13. Этап 5 — Релиз и защита (неделя 6, все)

### S-1 · Приёмка end-to-end и багфикс

`role:all` · `stage:5` · `P0` · ~3 ч на человека · нед. 6 · зависит: G4 (`ui-v1.0`) · блокирует: G5

- **Как делать:**
  1. Пройти чек-лист приёмки MVP (раздел 14) на чистом клоне в mock-режиме и в real-режиме (mock + реальный retrieval/LLM); каждый пункт отметить в `docs/e2e_checklist.md`.
  2. Триаж багов: blocker (ломает демо), major (заметно портит впечатление), minor (косметика). Blocker и major — чинить сразу владельцем зоны, minor — по возможности или в known issues.
  3. Перезапустить `eval_retrieval.py` и `eval_agent.py`, убедиться, что метрики не деградировали; обновить отчёты, если менялись данные/промпты/правила.
  4. Заморозить изменения: после приёмки — только bugfix с ревью.
- **Выход:** пройденный чек-лист, исправленные баги, актуальные отчёты.
- **Готово, когда:** все пункты приёмки отмечены; blocker/major закрыты; отчёты актуальны; CI зелёный на `main`.

### S-2 · Документация, релиз `v0.1`, демо и защита

`role:ui` (лид) + все · `stage:5` · `P0` · ~3–4 ч на человека · нед. 6 · зависит: S-1 · блокирует: G5

- **Как делать:**
  1. Финальный README: описание, возможности, скриншоты, быстрый старт, переменные окружения, сборка индекса, сид демо, деплой, ссылки на `docs/architecture.md`, `docs/DATA_CARD.md`, `docs/agent_rules.md`, `reports/retrieval_eval.md`, `reports/agent_eval.md`, дисклеймер и known issues.
  2. Проверить, что все документы актуальны и не противоречат коду (сигнатуры, env, команды).
  3. Релиз `v0.1`: тег, release notes (что умеет, как запустить, ограничения, авторы).
  4. Демо-сценарий на 5–7 минут (скрипт и прогон): онбординг → 3 варианта программы → выбор → первая тренировка с подбором веса → лог → адаптация с объяснениями → боль в колене → замена → питание → чат → дашборд; отдельно показать слайд с метриками retrieval/agent.
  5. Материалы к защите: презентация (проблема, идея, архитектура, RAG/агент, данные, оценка, демо, ограничения, вклад участников), при необходимости — текст отчёта.
- **Выход:** README, release `v0.1`, демо-скрипт, презентация.
- **Готово, когда:** релиз опубликован; демо проходит по скрипту; у каждого участника есть слайды/разделы по своей зоне; ссылки на деплой и отчёты работают.

---

## 14. Приёмка MVP (чек-лист)

Демо-сценарий должен проходить в mock-режиме (без ключей) и в real-режиме (реальный retrieval + LLM):

1. Чистый клон → `pip install -r requirements.txt` → сборка индекса → `scripts/seed_demo.py` → `streamlit run` запускается по README без ручных правок.
2. Онбординг: ввод данных → валидация → расчёт BMI/BMR/TDEE/калорий/БЖУ и предупреждений → профиль сохранён и переживает перезапуск.
3. Программа: генерация 3 вариантов недельного плана с обоснованием и цитатами → выбор → активный план виден по дням.
4. Тренировка: первая тренировка с подбором веса → ввод весов, повторов, RPE, самочувствия → завершение → экран адаптации с изменениями «было → стало» и причинами.
5. Адаптация по правилам: все подходы на верху при RPE ≤8 → вес растёт (+2.5 верх / +5 низ); недобор/RPE 10 → удержание; низкая готовность → разгрузка −10%; боль в колене → замена без упражнений с `knee_load` + флаг `see_doctor`; перерыв 8 дней → возврат с −10% и −1 подходом.
6. Питание: КБЖУ-цели под цель → меню на день/неделю → замена блюда → смена цели пересчитывает цели; ограничения профиля (например, вегетарианство + без лактозы) соблюдены; дисклеймер на месте.
7. Чат: «замени присед из-за колена», «заболел на неделю», «почему +2.5 кг?», «как прогресс?» → корректные действия, изменения отражены в плане/истории, есть источники или честный отказ.
8. Прогресс: графики веса, объёма, посещаемости, e1RM и готовности строятся из реальных логов и seed-истории.
9. Оценка: `reports/retrieval_eval.md` (Recall@5 ≥ 0.80, MRR@10 ≥ 0.65, nDCG@10 ≥ 0.65 или зафиксированное обоснованное ограничение) и `reports/agent_eval.md` (JSON ≥98%, constraints 100%, guardrails 0 нарушений, сценарии адаптации 100%) воспроизводимы командами из отчётов.
10. Деплой доступен по ссылке; README и docs актуальны; тег `v0.1` стоит; `ruff` и `pytest` зелёные.

---

## 15. Сводка оценок

| Роль | Задачи | Часы (без финального этапа) |
|---|---|---|
| DATA | K-3, D-1…D-8 | ~44 ч |
| RAG | K-1, R-0…R-9 | ~46 ч |
| AGENT | K-2, A-0…A-10 | ~56 ч |
| UI | U-0…U-10 | ~57 ч |

Плюс этап 5 (S-1, S-2): ~6–8 ч на человека. Оценки ориентировочные: если у роли освобождается время, она берёт `handoff`-задачи соседей или помогает с оценкой/ревью, но не правит чужие файлы напрямую.

**Балансировка нагрузки (если нужно):**

- RAG: при перегрузе недели 3 — упростить R-5 (RRF без реранкера), R-9 перенести на неделю 4, оценку R-8 сократить до 3 конфигураций.
- AGENT: A-5 и A-8 можно отдать на ревью RAG/UI, но владелец кода остаётся AGENT; A-3 и A-4 — самые важные, их не сокращаем.
- UI: U-10 (P2) можно снять первым; U-5/U-6/U-7 — P1, но нужны для полного демо.
- DATA: после G1 свободное время — помощь с golden set/фикстурами под новые сценарии, которые просят AGENT и UI.

---

## 16. Follow-up: что доделать/переделать DATA и RAG (статус на 2026-12-22)

**Статус к этой дате:**
- DATA: PR #2 (`data-v1.0`, D-1…D-8, K-3) в `main`; `validate_data.py` проходит, тесты 11/11.
- RAG: PR #4 (`feat/r-rag-retrieval`, R-0…R-8, K-1) открыт, CI зелёный; тег `retrieval-v1.0`
  не выставлен — Recall@5 0.668 при пороге 0.80 из-за неполной разметки golden set.
- AGENT: K-2 и A-0…A-9 сделаны (этот PR): контракты, LLM-клиент/MockLLM, калькуляторы,
  `agent_rules.md`, планировщик, адаптация, особые случаи, питание, оркестратор,
  `scripts/eval_agent.py`, `reports/agent_eval.md` (все пороги выполнены на mock-прогоне).
  A-10 (поддержка) и реальная интеграция A-6 — после мержа PR RAG и интеграции UI.
- UI: ещё не начинал; для старта экранов на моках нужен только этот PR (K-2).

### DATA-9 · Переразметка golden set D-6 и протокол метрик (follow-up)
`role:data` · `stage:1` · `P0` · ~1–2 ч · зависит: PR #2 · блокирует: RAG-11, G2
- **Как делать:**
  1. Для 15 запросов `exercise_by_muscle` разметить **все** упражнения каталога с целевой мышцей:
     `primary_muscles` → `grade 2`, `secondary_muscles` → `grade 1` (скриптом из `data/exercises.json`,
     затем выборочная ручная проверка). Сейчас 35/35 результатов в топ-5 — валидные упражнения,
     но не размеченные (см. `reports/retrieval_eval.md`).
  2. Смешанные `safety`-запросы (q036/q039/q044/q045): размечать отдельно упражнения и KB либо
     зафиксировать в протоколе раздельную оценку по `kind` (топ-5 на каждый kind).
  3. Обновить `reports/retrieval_eval_protocol.md`: полная разметка multi-relevant запросов;
     убрать потолок Recall@5 для запросов с >5 релевантными — ввести справочную `Hit@5` как
     основную recall-метрику (≥0.95) и/или считать Recall@5 от `min(5, |relevant|)`;
     MRR@10 и nDCG@10 оставить.
  4. Прогнать `validate_data.py` (id/grade/дубли/≥1 relevant) и передать RAG на переоценку.
- **Выход:** обновлённые `data/eval/retrieval_queries.json` и `reports/retrieval_eval_protocol.md`.
- **Готово, когда:** разметка полная по `exercise_by_muscle`, протокол однозначно определяет
  метрики, RAG подтвердил и перезапустил оценку (RAG-11).

### DATA-10 · Каталог: `home_basic` у упражнения и шаблонные ошибки
`role:data` · `stage:1` · `P1` · ~1–2 ч · зависит: PR #2 · блокирует: — (желательно до демо)
- **Как делать:**
  1. `exercise_ball_crunch` имеет `equipment: ["home_basic"]` (`data/exercises.json:7230`).
     `home_basic` — пресет, а не инвентарь: у зала (9 единиц без `home_basic`) упражнение не
     проходит `include_equipment`. Добавить `exercise_ball` в `data/taxonomy.json` (и при
     необходимости в пресет дома) либо убрать упражнение из каталога; в `validate_data.py`
     запретить `home_basic` в `exercises[].equipment`.
  2. Шаблонные «частые ошибки»: 20 упражнений делят один набор, из-за чего `push_up`,
     `chest_dips`, `bench_dips` получили «Не отрывайте таз от скамьи» и «без резкого падения
     на грудь». Исправить ошибки для упражнений без скамьи/с собственным весом (как минимум
     для push-up и dips), лучше — генерировать по техникам/паттерну, а не один список на группу.
  3. Пересобрать `python scripts/build_exercises.py --offline`, обновить статистику в
     `docs/DATA_CARD.md`, прогнать `validate_data.py`.
- **Выход:** исправленные `data/exercises.json`, `data/taxonomy.json`/`selected_exercises.json`,
  `validate_data.py`, обновлённый `DATA_CARD.md`.
- **Готово, когда:** валидатор запрещает `home_basic` в оборудовании упражнений; ошибки
  push-up/dips корректны; `build_exercises.py --offline` воспроизводим.

### DATA-11 · Вычитка техники топ-20–30 упражнений (качество контента)
`role:data` · `stage:1` · `P1` · ~2–4 ч · зависит: DATA-10 · блокирует: — (не блокирует G2)
- **Как делать:**
  1. Техника — сырой машинный перевод: медиана ~645 символов, максимум 1799 (`zercher_squat`),
     отдельные «шаги» до 782 символов; артефакты: «опускание гири» в жиме штанги, «опустите
     штангу» в тяге блока, «36 дюймов» в отжиманиях. Сжать до 4–7 коротких шагов (≤200 символов)
     в повелительном наклонении для топ-20–30 упражнений из планов/seed/демо (присед, жим лёжа,
     становая, румынская, подтягивания, тяга блока, отжимания, жим стоя, выпады, планка и т.п.).
  2. Проверить `mistakes` и `contraindications` у этих же упражнений.
  3. Пересобрать каталог (`build_exercises.py --offline`/кэш переводов), `validate_data.py`,
     дописать ограничение в `docs/DATA_CARD.md` (если часть техники осталась машинной).
- **Выход:** обновлённые карточки топ-20–30 упражнений, `DATA_CARD.md`.
- **Готово, когда:** шаги короткие и императивные, артефактов перевода нет; остальные карточки
  честно помечены как машинный черновик.

### DATA-12 · Гигиена данных, документация и тег `data-v1.0`
`role:data` · `stage:1` · `P2` · ~30 мин · зависит: PR #2 · блокирует: формальный G1-тег
- **Как делать:**
  1. `docs/DATA_CARD.md:50`: «153 уникальных упражнения в планах» — неверно: `validate_data.py:1225`
     складывает размер множеств по каждому плану (153), всего вхождений 156, глобально уникальных 55.
     Поправить формулировку/подсчёт и подпись в `scripts/validate_data.py`.
  2. `data/raw/` в `.gitignore`, но `data/raw/exercises_raw.json` (~1 МБ) добавлен через
     `git add -f`. Узаконить: исключение `!data/raw/exercises_raw.json` в `.gitignore` (или
     убрать `data/raw/` из игнора и описать в DATA_CARD).
  3. Согласовать `data/kb/safety/knee_safety.md` (советует жим ногами/гакк как щадящие) с тегами
     `knee_load` у этих упражнений — добавить оговорку «если не вызывает боли».
  4. Создать git-тег `data-v1.0` на текущем `main` (его ещё нет); убедиться, что CI job
     `data-validate` из PR RAG зелёный на `main`.
- **Выход:** исправленные docs/ignore/validator, тег `data-v1.0`.
- **Готово, когда:** тег стоит, CI зелёный, несоответствий в DATA_CARD нет.

### RAG-10 · Ревью и мерж PR #4, совместимость с контрактами K-2
`role:rag` · `stage:2` · `P0` · ~1 ч · зависит: PR #4 (ветка `feat/r-rag-retrieval`) · блокирует: G2, RAG-11, RAG-12, UI-8
- **Как делать:**
  1. Провести ревью PR #4 (RAG↔AGENT: точки стыковки — `RetrievedDoc`, `SearchFilters`,
     `RetrievalService`), влить в `main`.
  2. Убедиться, что `src/gym_ai/services.py` (AGENT) работает с реальным фасадом:
     `GymServices(use_mocks=False, retrieval=RetrievalService(index_dir=...))`:
     `find_exercises(query, filters, k)`, `find_knowledge`, `substitute_exercise(exercise_id, reason, constraints, k)`
     принимают `schemas.SearchFilters` (Pydantic) и `dict`; поля `RetrievedDoc` совпадают.
     Если RAG-модели конфликтуют с `schemas.py` — оставить один набор (общий `schemas.py`),
     RAG-импорты перевести на него без ломающих изменений.
  3. Совместить тестовую инфраструктуру: RAG добавляет `pytest.ini` и `tests/conftest.py`,
     AGENT — `pyproject.toml` (`pythonpath`) и `tests/agent_support.py`. После мержа прогнать
     `pytest -q -m "not slow"` (должны пройти оба набора), `ruff check src scripts tests`.
  4. Собрать индекс (`python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index --force`)
     и прогнать smoke: `GymServices(use_mocks=False)` → `generate_plan_options("p01")`,
     `submit_workout(log)`, `ask_agent("p01", "замени присед из-за колена")`.
- **Выход:** PR #4 в `main`, зелёный объединённый CI, smoke реального retrieval с AGENT.
- **Готово, когда:** оба набора тестов и линтер зелёные; `RetrievalService` совместим с K-2;
  `USE_MOCKS=0` работает на собранном индексе.

### RAG-11 · Переоценка retrieval после DATA-9 и тег `retrieval-v1.0`
`role:rag` · `stage:2` · `P0` · ~1 ч · зависит: RAG-10, DATA-9 · блокирует: G2, UI-8 (финальное демо)
- **Как делать:**
  1. После обновления golden set (DATA-9) перезапустить `scripts/eval_retrieval.py` на полном
     индексе `data-v1.0` по обновлённому протоколу (Recall@5/10, Hit@5, MRR@10, nDCG@10, latency).
  2. Обновить `reports/retrieval_eval.md` и `reports/rag_handoff.md` (таблица конфигов, метрики,
     вывод, что разметка исправлена); сравнить с прошлым прогоном (MRR 0.940, nDCG 0.771).
  3. Если пороги достигнуты — поставить тег `retrieval-v1.0`, закрыть G2; если нет — error
     analysis и issues DATA/RAG по конкретным запросам (не подгонять разметку под выдачу).
- **Выход:** обновлённые отчёты, тег `retrieval-v1.0`, закрытый G2.
- **Готово, когда:** метрики ≥ порогов на обновлённом golden set, отчёт воспроизводим, тег стоит.

### RAG-12 · R-9: поддержка после интеграции AGENT/UI
`role:rag` · `stage:2` · `P1` · ~4 ч · зависит: RAG-10, A-6 · блокирует: A-10, UI-8, G4
- **Как делать:**
  1. Добавить `@pytest.mark.slow` интеграционный тест: реальный `RetrievalService` +
     `GymServices(use_mocks=False)` + `MockLLM` → 3 плана на 2–3 профилях фикстур
     (`A-6`: валидность, отсутствие запрещённых упражнений, citations из KB).
  2. Прогнать реальные запросы планировщика по слотам (`squat`, `hinge`, `horizontal_push`,
     `vertical_pull`, `shoulders_rear`, `core` и т.д.) и `substitute_exercise` при
     `knee_pain`/`lower_back_pain`/`equipment`: убедиться, что фильтры R-4/R-6 работают с
     `schemas.SearchFilters` и `home_context`, а замены не возвращают `knee_load`/`lower_back_load`.
  3. Производительность и холодный старт для демо: загрузка e5-small + индекса, `st.cache_resource`
     на стороне UI (U-8), инструкция сборки индекса в README, поведение при отсутствии индекса.
  4. Закрыть `handoff`-issues от AGENT/UI по поиску (R-9), обновить `reports/retrieval_eval.md`
     после правок (не хуже `retrieval-v1.0`).
- **Выход:** интеграционный тест, исправления поиска, README/инструкции.
- **Готово, когда:** A-6 принят на реальном retrieval, все `handoff`-issues по retrieval закрыты,
  холодный старт задокументирован, eval не деградировал.

