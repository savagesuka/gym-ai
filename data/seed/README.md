# Seed-набор K-3 (`data/seed/`)

Минимальный самодостаточный набор данных для параллельной разработки RAG (R-1, R-2),
AGENT (A-3, mock-фасад K-2) и UI (U-2), пока полный `data-v1.0` (D-1…D-7) ещё собирается.
Все файлы — строго в формате схем K-2 (`src/gym_ai/schemas.py`) и таксономии `data/taxonomy.json`.

## Что в каждом файле

| Файл | Что внутри | Для чего |
|---|---|---|
| `exercises.json` | 20 упражнений (`Exercise`): жим лёжа (штанга и гантели), отжимания, присед со штангой, гоблет-присед, присед с собственным весом, становая, румынская тяга, ягодичный мост (со штангой и без), подтягивания, тяга верхнего блока, тяга гантели одной рукой, тяга блока к поясу, жим стоя, жим гантелей сидя, сгибания на бицепс, разгибания на трицепс, планка, dead bug | Каталог для индексации RAG, mock-фасада и тестов планировщика. `substitutes` указывают только на упражнения из этого же файла |
| `kb/` | 5 мини-документов (front-matter как в `data/kb/`): `training/seed_full_body_split.md` (фулбоди-сплит), `training/seed_progression.md` (прогрессия, RPE), `training/seed_exercise_substitution.md` (замена упражнений), `nutrition/seed_calorie_deficit.md` (дефицит калорий и белок), `recovery/seed_sleep.md` (сон) | Мини-база знаний для проверки поиска `find_knowledge` и цитирования |
| `products.json` | 10 продуктов на 100 г (курица, яйцо, рис, брокколи, оливковое масло, овсянка, молоко, банан, творог, ягоды) с заголовком (`version`, `basis`, `source`) | Основа для расчёта блюд и mock-меню |
| `meals.json` | 6 блюд (`Meal`): 2 завтрака, 2 обеда, 1 ужин, 1 перекус; КБЖУ на порцию и `tags` рассчитаны из `products.json` | Mock-меню (`generate_nutrition_plan`, `swap_meal`) |
| `profiles.json` | 2 профиля (`UserProfile`): `s01` — новичок, похудение, зал (3 дня); `s02` — опытный, набор массы, зал (5 дней) | Mock-фасад (`get_profile`, планирование) |
| `logs.json` | 2 лога (`WorkoutLog`): `s_l01` (s01) — все подходы на верхней границе при RPE 7–8 → ожидается повышение веса; `s_l02` (s02) — недобор повторов в жиме лёжа → удержание, тяги на верхней границе → повышение | Mock `submit_workout`, черновые тесты адаптации |
| `toy_queries.json` | 10 запросов для черновой проверки поиска в формате D-6 (`id`, `query`, `category`, `relevant[{kind, id, grade}]`, `notes`), id существуют в `seed/exercises.json` и `seed/kb/` | Черновая оценка ретривера на seed (R-1/R-2) |

## Соглашения

- `exercises.json`, `profiles.json`, `logs.json` — JSON-массивы; `products.json`, `meals.json`,
  `toy_queries.json` — объекты с заголовком и списком (`products`, `meals`, `queries`).
- Идентификаторы упражнений совпадают с `data/exercises.json` (полный каталог), поэтому seed
  можно без изменений заменить на полный каталог.
- `profiles.json`: для зала `equipment` — 9 позиций таксономии без `home_basic` (`barbell`,
  `dumbbell`, `machine`, `cable`, `bodyweight`, `kettlebell`, `bands`, `pullup_bar`, `bench`).
- `logs.json`: `plan_id` (`seed_plan_s01`, `seed_plan_s02`) — ссылка на план, который генерирует
  mock-планировщик; в seed-наборе сами планы не хранятся. Целевые поля `ExerciseLog`
  согласованы с типовыми диапазонами (6–8 / 8–12 / 10–12 повторов).
- `toy_queries.json` использует те же категории, что и golden set D-6 (`exercise_by_muscle`,
  `equipment`, `slang`, `safety`, `goal`, `nutrition`), и только оценки `grade` 1 и 2.
- КБЖУ блюд: `kcal ≈ 4·protein + 9·fat + 4·carbs` (±10%); теги диет ставятся, только если они
  есть у каждого ингредиента; `quick_15` — при `minutes ≤ 15`; `high_protein` — при белке ≥ 25 г.

## Проверка

Seed-набор проверяется вместе с остальными данными:

```bash
python scripts/validate_data.py
```

## Как обновлять

Seed — замороженный снимок для параллельной разработки. При изменении полного каталога
(D-2) seed не пересобирается автоматически: обновите его отдельным PR, если контракт K-2
изменился. После готовности `data-v1.0` mock-фасад и RAG переключаются на полные файлы
`data/exercises.json`, `data/kb/`, `data/products.json`, `data/meals.json`.
