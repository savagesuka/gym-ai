# Контракты gym-ai (K-2)

Единый источник истины — `src/gym_ai/schemas.py` (Pydantic v2) и `src/gym_ai/services.py`.
Изменения контракта — только обратно совместимые (новые поля с дефолтами); после G0 — PR с
approve AGENT и затронутого разработчика.

## 1. Модели (`src/gym_ai/schemas.py`)

- `UserProfile`: `user_id, name, sex (male|female), age, height_cm, weight_kg,
  goal (cut|maintain|bulk), experience (beginner|intermediate|advanced), days_per_week (2–6),
  training_place (gym|home), equipment[], injuries[], medical_notes[], dietary[],
  disliked_products[], sleep_hours, steps_per_day, activity_level (sedentary|light|moderate|high),
  updated_at`.
- `Exercise`: `id, name_ru, name_en, aliases[], primary_muscles[], secondary_muscles[],
  equipment[], movement_pattern, difficulty, technique[], mistakes[], contraindications[],
  substitutes[], media_url, source, license`.
- `RetrievedDoc`: `id, kind (exercise|knowledge|meal), title, text, score, metadata, source`.
- `SearchFilters`: `include_muscles[], exclude_muscles[], include_equipment[], exclude_equipment[],
  exclude_load_tags[], difficulty_max, category, goals[], levels[], home_context, prefer_ids[],
  family_ids[], exclude_ids[]` (последние три — обратно совместимое расширение RAG).
- `PlanExercise`: `exercise_id, name_ru, sets, rep_min, rep_max, rest_sec,
  target_weight_kg|None, rir|None, target_reps|None, note, technique_short`.
  `target_reps` — дополнительная цель по повторам после `increase_reps` (None — работать в
  диапазоне `rep_min..rep_max`).
- `WorkoutDay`: `day_index, title, focus_muscles[], exercises[], estimated_minutes`.
- `WeekPlan`: `plan_id, user_id, variant (conservative|balanced|intense), created_at, goal,
  split_name, days_per_week, days[], summary, rationale, citations[]`.
- `SetLog`: `set_index, weight_kg|None, reps, rpe|None, done`.
- `ExerciseLog`: `exercise_id, target_sets, target_rep_min, target_rep_max, target_weight_kg|None,
  sets[], note, pain, pain_location|None, substituted_from|None`.
- `Readiness`: `sleep_quality, soreness, energy, stress` (1–5).
- `WorkoutLog`: `log_id, user_id, plan_id, day_index, date, entries[], readiness, duration_min|None, note`.
- `Change`: `exercise_id, exercise_name, change_type, field, old_value, new_value, reason`;
  `change_type ∈ {increase_weight, increase_reps, hold, decrease_weight, deload, replace,
  change_sets, rotate_reps, no_change}`.
- `AdaptationResult`: `next_day: WorkoutDay, changes: list[Change], summary, flags[],
  citations[]` (citations — id документов KB).
- `ExerciseState`: `consecutive_failures, stagnant_weeks, last_e1rm, last_weight_kg`.
- `PlanState`: `plan_id, user_id, last_deload_at, last_log_at, exercise_states{},
  flags[]` (flags — опциональное расширение).
- `Meal`: `id, name, meal_type (breakfast|lunch|dinner|snack), kcal, protein_g, fat_g, carbs_g,
  tags[], ingredients[{product_id, grams}], minutes, instructions_short`.
- `DayMenu`: `day_index, meals[], totals` (`totals["kcal"|"protein_g"|"fat_g"|"carbs_g"]`).
- `NutritionPlan`: `user_id, goal, bmr, tdee, calories, protein_g, fat_g, carbs_g, days[], notes,
  citations[]`.
- `AgentReply`: `text, actions: list[dict], citations: list[RetrievedDoc], updated_entities[],
  intent` (поле `intent` — опциональное расширение для тестов/аналитики).
- `ProfileCalculations`: `bmi, bmr, tdee, target_kcal, protein_g, fat_g, carbs_g,
  weekly_rate_kg, eta_weeks|None, warnings[]`.
- `ProgressSummary`: `weight_series[], weekly_volume[{week, volume_kg}], adherence{},
  prs[{exercise_id, exercise_name, e1rm, weight_kg, reps}], readiness_avg{}, summary`.
- `BodyWeightEntry`: `date, weight_kg`.

Все модели наследуют `GymModel` (`extra="ignore"`), чтобы фикстуры и данные могли расширяться.

## 2. Фасад (`src/gym_ai/services.py`)

Модульные функции (делегируют в `get_services()`):

```python
get_profile(user_id: str) -> UserProfile | None
save_profile(profile: UserProfile) -> None
calc_profile_preview(profile: UserProfile) -> ProfileCalculations
generate_plan_options(user_id: str) -> list[WeekPlan]
set_active_plan(user_id: str, plan_id: str) -> None
get_active_plan(user_id: str) -> WeekPlan | None
get_today_workout(user_id: str) -> WorkoutDay | None
submit_workout(log: WorkoutLog) -> AdaptationResult
generate_nutrition_plan(user_id: str) -> NutritionPlan
swap_meal(user_id: str, day_index: int, meal_index: int) -> NutritionPlan
ask_agent(user_id: str, message: str) -> AgentReply
get_history(user_id: str) -> list[WorkoutLog]
get_progress(user_id: str) -> ProgressSummary
add_body_weight(user_id: str, weight_kg: float, date: str | None = None) -> None
reset_services(services: GymServices | None = None) -> None
```

`GymServices` дополнительно предоставляет: `register_plan`, `update_plan`, `get_plan_state`,
`get_last_adaptation`, `apply_return_protocol`, `shift_missed_day`, `get_nutrition_plan`,
`get_chat_history`, `apply_return_protocol_to_plan`.

Retrieval-фасад (Protocol; реализуется `RetrievalService` RAG или `LocalRetrieval`):

```python
find_exercises(query: str, filters: SearchFilters | dict | None = None, k: int = 5) -> list[RetrievedDoc]
find_knowledge(query: str, filters: SearchFilters | dict | None = None, k: int = 5) -> list[RetrievedDoc]
substitute_exercise(exercise_id: str, reason: str, constraints: SearchFilters | dict | None = None,
                    k: int = 3) -> list[RetrievedDoc]
```

## 3. Семантика фильтров (R-4)

- `include_muscles` — пересечение с `primary_muscles ∪ secondary_muscles`;
- `exclude_muscles` — нет пересечения с `primary_muscles`;
- `include_equipment` — оборудование упражнения ⊆ разрешённого множества (с `bodyweight` всегда);
  если список пуст и `home_context=True` — разрешено `home_basic + bodyweight`;
- `exclude_equipment`, `exclude_load_tags` — жёсткие исключения (пересечение с `contraindications` пусто);
- `difficulty_max` — `beginner < intermediate < advanced`;
- для KB: `category`, `goals`, `levels` — по front-matter (если поле документа пустое — документ
  универсален); `prefer_ids/family_ids` — только мягкий приоритет ранжирования, `exclude_ids` — жёсткое исключение.

## 4. Хранилище и ошибки

- `InMemoryStore` — реализация K-2 для mock/тестов (поля: `profiles, plans, plan_options,
  active_plans, plan_states, logs, adaptations, nutrition_plans, chat_history, body_weights`).
  UI-роль заменит его на SQLite-репозиторий (U-1) с тем же интерфейсом фасада.
- `ValueError` — неизвестный профиль/план, план чужого пользователя, некорректный вызов.
- `RuntimeError` — real-retrieval недоступен (`gym_ai.retrieval` ещё не смержен / индекс не собран).
- LLM-ошибки (`LLMError`, `StructuredOutputError`) не должны ронять приложение: планировщик
  переходит на детерминированный fallback, питание — на шаблонный текст.

## 5. Примеры

```python
from gym_ai.services import GymServices
from gym_ai.schemas import UserProfile

svc = GymServices(use_mocks=True)          # mock: seed + LocalRetrieval + MockLLM
svc.save_profile(UserProfile(...))
plans = svc.generate_plan_options("u1")     # 3 варианта WeekPlan
svc.set_active_plan("u1", plans[1].plan_id)
today = svc.get_today_workout("u1")         # WorkoutDay
result = svc.submit_workout(log)            # AdaptationResult + обновлённый план
reply = svc.ask_agent("u1", "замени присед из-за колена")
```

## 6. Связь с PR RAG

`RetrievalService` RAG возвращает объекты своего локального `RetrievedDoc` (поля совпадают);
`SearchFilters` RAG принимает `dict`/Pydantic и игнорирует новые поля. `GymServices(use_mocks=False)`
лениво импортирует `gym_ai.retrieval.retrieval_service.RetrievalService(index_dir=INDEX_DIR)`.
Если между PR есть расхождения по именам методов — заводится `handoff`-issue на RAG (R-9).

AGENT передаёт фильтры в retrieval как обычный `dict` (`filters.model_dump()`), потому что
`query_understanding.normalize` в RAG принимает `dict` или собственный `SearchFilters`, а не
чужую Pydantic-модель; `LocalRetrieval` и `RetrievalService.substitute_exercise` принимают оба
варианта. Такой вызов совместим с обоими реализациями без изменений кода.
