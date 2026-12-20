# Фикстуры D-7: профили, планы, логи и состояния

Набор данных для тестов планировщика (A-3/A-6), движка адаптации (A-4/A-5), питания (A-8)
и оценки агента (A-9). Формат полей соответствует моделям из `src/gym_ai/schemas.py` (K-2).

## Состав

```
data/fixtures/
├── README.md                      — этот файл
├── expected.md                    — таблица «сценарий → ожидаемые свойства результата»
├── profiles/p01.json … p10.json   — 10 профилей (UserProfile)
├── plans/pl_p0X_*.json            — 9 базовых недельных планов (WeekPlan) для профилей с логами
├── logs/l01_all_top_rpe7.json … l09_plateau_3weeks.json — 9 сценариев (WorkoutLog)
└── states/l01_all_top_rpe7.json … l09_plateau_3weeks.json — начальные PlanState к каждому логу
```

Имена файлов логов и состояний совпадают: `logs/<log_id>.json` ↔ `states/<log_id>.json`;
`log_id` равен имени файла без расширения.

## Профили (`profiles/pNN.json`)

| id | Имя | Пол | Возраст | Рост/вес | Цель | Уровень | Дней | Место | Особенности |
|---|---|---|---|---|---|---|---|---|---|
| p01 | Анна | female | 28 | 165 / 72 | cut | beginner | 3 | зал | сон 7, шаги 6000, moderate |
| p02 | Иван | male | 35 | 182 / 95 | cut | beginner | 3 | зал | сон 6, шаги 4000, sedentary, не любит гречку |
| p03 | Олег | male | 24 | 178 / 68 | bulk | intermediate | 4 | зал | сон 8, шаги 8000, light |
| p04 | Мария | female | 31 | 170 / 62 | maintain | intermediate | 4 | зал | травма: боль в колене (бег, глубокие приседания) |
| p05 | Дмитрий | male | 42 | 176 / 88 | cut | beginner | 2 | дом | dumbbell, bands, pullup_bar, bodyweight; сон 6.5, шаги 7000; не любит тофу |
| p06 | Сергей | male | 22 | 185 / 80 | bulk | advanced | 5 | зал | сон 8, шаги 10000, high |
| p07 | Елена | female | 29 | 160 / 58 | maintain | beginner | 3 | дом | bands, dumbbell, bodyweight; vegetarian + lactose_free; сон 7.5 |
| p08 | Павел | male | 38 | 174 / 90 | cut | intermediate | 4 | зал | травма: боль в пояснице; сон 5, шаги 5000, sedentary |
| p09 | Алина | female | 26 | 168 / 60 | bulk | beginner | 3 | зал | сон 7, шаги 6000, moderate |
| p10 | Виктор | male | 51 | 170 / 82 | maintain | beginner | 2 | зал | medical_notes: [«гипертония»]; сон 7, шаги 6000, light |

Соглашения:

- `equipment` для зала — 9 позиций таксономии: `barbell`, `dumbbell`, `machine`, `cable`, `bodyweight`,
  `kettlebell`, `bands`, `pullup_bar`, `bench` (всё, кроме `home_basic`).
- `equipment` для дома — только реально доступный инвентарь; упражнения с оборудованием, которого нет
  в профиле (например, `bench`), планировщику недоступны (`bodyweight` доступен всегда).
- `dietary` использует id диетических тегов из `data/taxonomy.json` (`vegetarian`, `lactose_free`, …).
- `disliked_products` — русские названия продуктов (подстрока в названии блюда/ингредиента):
  у `p02` — «гречка» (блюда `turkey_buckwheat_vegetable_salad`, `buckwheat_porridge_milk`,
  `beef_buckwheat_cucumber_tomato`), у `p05` — «тофу» (блюда с `tofu`).
- `sleep_hours` и `steps_per_day` — привычные значения профиля; `readiness` в логе — оценка конкретного
  дня (1–5), она может отличаться от привычного `sleep_hours`.

## Планы (`plans/pl_p0X_*.json`, `WeekPlan`)

| plan_id | Профиль | Вариант | Сплит | Дней |
|---|---|---|---|---|
| `pl_p01_balanced` | p01 | balanced | `full_body_3_days` | 3 |
| `pl_p02_balanced` | p02 | balanced | `full_body_3_days` | 3 |
| `pl_p03_balanced` | p03 | balanced | `upper_lower_4_days` | 4 |
| `pl_p04_balanced` | p04 | balanced | `upper_lower_4_days` | 4 |
| `pl_p05_balanced` | p05 | balanced | `full_body_2_days` | 2 |
| `pl_p06_intense` | p06 | intense | `upper_lower_ppl_5_days` | 5 |
| `pl_p07_balanced` | p07 | balanced | `full_body_3_days` | 3 |
| `pl_p08_balanced` | p08 | balanced | `upper_lower_4_days` | 4 |
| `pl_p09_balanced` | p09 | balanced | `full_body_3_days` | 3 |

- В каждом дне 4–6 упражнений, `day_index` с 1, без дублей; все `exercise_id` существуют в
  `data/exercises.json`; `name_ru` и `technique_short` взяты из каталога.
- `citations` — список id документов KB (`data/kb/**`), использованных как обоснование плана.
- `target_weight_kg` — вес в кг (для гантелей — вес одной гантели); `null` у упражнений с собственным
  весом (подтягивания, планка и т.п.) с `note: "Собственный вес"`.
- Оборудование всех упражнений плана входит в `equipment` профиля (с учётом `bench` и `kettlebell`
  в зале).
- `pl_p04_balanced` составлен 2026-11-15 **до** обращения Марии с болью в колене (профиль обновлён
  2026-11-30) и содержит упражнения с тегом `knee_load` — это исходный план для сценария `l05`.
- `pl_p08_balanced` не содержит упражнений с тегом `lower_back_load` (травма поясницы в профиле p08).

## Логи (`logs/*.json`, `WorkoutLog`) и состояния (`states/*.json`, `PlanState`)

| Лог | Профиль | План / день | Сценарий |
|---|---|---|---|
| `l01_all_top_rpe7` | p01 | `pl_p01_balanced` / 1 | все подходы на верхней границе, RPE 7–8 → повышение веса |
| `l02_mid_range_rpe8` | p02 | `pl_p02_balanced` / 1 | все подходы, середина диапазона, RPE 8 → +1 повтор |
| `l03_missed_reps_rpe9` | p03 | `pl_p03_balanced` / 1 | жим лёжа ниже `rep_min`, RPE 9–9.5 → удержание |
| `l04_rpe10_all_top` | p09 | `pl_p09_balanced` / 1 | верх диапазона при RPE 10 → удержание |
| `l05_knee_pain` | p04 | `pl_p04_balanced` / 1 | боль в колене на приседаниях и жиме ногами → замена + врач |
| `l06_low_readiness` | p05 | `pl_p05_balanced` / 1 | сон 2, крепатура 5, энергия 2 → разгрузка −10%, RPE ≤ 7 |
| `l07_gap_8_days` | p07 | `pl_p07_balanced` / 1 | `last_log_at` 8 дней назад → возврат −10%, −1 подход |
| `l08_two_fails_history` | p08 | `pl_p08_balanced` / 1 | `consecutive_failures = 2` + неудача → deload −10% по упражнению |
| `l09_plateau_3weeks` | p06 | `pl_p06_intense` / 1 | `stagnant_weeks = 3`, e1RM не растёт → ротация повторов / замена |

Соглашения:

- Дата всех логов — `2026-12-01`. В начальных состояниях `last_log_at = "2026-11-28"` (кроме `l07` —
  `"2026-11-23"`), `last_deload_at = "2026-11-17"` (2 недели назад).
- В каждом `ExerciseLog` целевые поля (`target_sets`, `target_rep_min`, `target_rep_max`,
  `target_weight_kg`) совпадают с упражнением дня плана; все подходы `done = true`.
- `pain_location = null` и `substituted_from = null`, если боли/замены не было; при боли
  `pain = true` и `pain_location` — «колено» (`l05`).
- `Readiness`: `sleep_quality`, `soreness`, `energy`, `stress` — целые 1–5. Низкая готовность
  (правило 2): `sleep_quality ≤ 2` или `energy ≤ 2` или `soreness ≥ 4` — только `l06`.
- `states/*.json` — начальное `PlanState` **до** применения лога: `exercise_states` заполнено для всех
  упражнений плана (`last_e1rm` = вес × (1 + `rep_max`/30), `last_weight_kg` = целевой вес,
  `consecutive_failures = 0`, `stagnant_weeks = 0`), с точечными изменениями:
  - `l07`: `last_log_at = "2026-11-23"` (перерыв 8 дней);
  - `l08`: `dumbbell_bench_press` → `consecutive_failures = 2`, `last_e1rm = 26.0`, `last_weight_kg = 20.0`;
  - `l09`: `barbell_bench_press` → `stagnant_weeks = 3`, `last_e1rm = 114.0`, `last_weight_kg = 90.0`;
  - `l01`–`l07`: `last_e1rm` чуть ниже e1RM текущего лога (прошлая тренировка была на 1 повтор меньше),
    чтобы `stagnant_weeks` не рос на обычных тренировках.

## Как использовать

```python
import json
from pathlib import Path

fix = Path("data/fixtures")
profile = json.loads((fix / "profiles" / "p01.json").read_text(encoding="utf-8"))
plan = json.loads((fix / "plans" / "pl_p01_balanced.json").read_text(encoding="utf-8"))
log = json.loads((fix / "logs" / "l01_all_top_rpe7.json").read_text(encoding="utf-8"))
state = json.loads((fix / "states" / "l01_all_top_rpe7.json").read_text(encoding="utf-8"))
# result = adapt(log, plan, state, profile, retrieval)
```

Ожидаемые свойства результата для каждого сценария — в `expected.md`; точки, требующие согласования
формулировок с AGENT (A-2), перечислены в разделе 12 `expected.md`.

## Проверка

Фикстуры валидируются `python scripts/validate_data.py` (схемы профилей/планов/логов/состояний,
ссылки на упражнения, оборудование, соответствие лога плану, KB-citations).
