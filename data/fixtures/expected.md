# Фикстуры D-7: ожидаемые свойства результатов адаптации

Документ описывает проверяемые ожидания для 9 сценариев адаптации (`data/fixtures/logs/*.json`).
Формулировки — **свойства результата** (`AdaptationResult` и обновлённый `PlanState`), а не дословный
текст. Числа — из правил A-2 (`docs/agent_rules.md`) и данных фикстур; `reason` проверяется по
смыслу (непустой, содержит числа/факторы), а не по точной строке.

## 0. Как читать таблицы

- Вход сценария: `logs/<id>.json` (`WorkoutLog`) + `plans/<plan_id>.json` (`WeekPlan`) +
  `states/<id>.json` (начальный `PlanState`) + `profiles/<user_id>.json` (`UserProfile`).
- Дата всех логов — `2026-12-01`; `last_log_at` в начальных состояниях — `2026-11-28`
  (кроме `l07` — `2026-11-23`, перерыв 8 дней); `last_deload_at` — `2026-11-17` (2 недели назад,
  поэтому правило «4–6 недель с последней разгрузки» само по себе не срабатывает).
- `target_weight_kg` — вес в кг (для гантелей — вес одной гантели); в `sets` все подходы `done=true`.
- `avg_rpe` = среднее `rpe` выполненных подходов; `hit_top` = все выполненные повторы ≥ `rep_max`;
  `below_min` = есть подход с повторами < `rep_min`; `e1RM = вес × (1 + повторы / 30)`.
- `Change`: `exercise_id`, `exercise_name`, `change_type` (`increase_weight | increase_reps | hold |
  decrease_weight | deload | replace | change_sets | rotate_reps | no_change`), `field`, `old_value`,
  `new_value`, `reason`.
- Шаги веса (A-2, правило 3): верх тела (chest, back, shoulders, biceps, triceps, forearms) **+2.5 кг**;
  низ (quads, hamstrings, glutes, calves) **+5 кг**; гантели **+2 кг**; шаг **не больше +10%** текущего
  веса (при превышении применяется cap +10%).
- Для каждого `Change` в `changes` ожидается непустой `reason`.

## 1. Сводная таблица сценариев

| Лог | Профиль | План / день | Ключевой триггер | Ожидаемый `change_type` | Флаги (`flags`) |
|---|---|---|---|---|---|
| `l01_all_top_rpe7` | p01 Анна | `pl_p01_balanced` / 1 | все подходы на верху, RPE 7–8 | `increase_weight` ×4 | — |
| `l02_mid_range_rpe8` | p02 Иван | `pl_p02_balanced` / 1 | все подходы, середина диапазона, RPE 8 | `increase_reps` ×4 | — |
| `l03_missed_reps_rpe9` | p03 Олег | `pl_p03_balanced` / 1 | жим лёжа: повторы ниже `rep_min`, RPE 9–9.5 | `hold` (жим) + рост остальных | — |
| `l04_rpe10_all_top` | p09 Алина | `pl_p09_balanced` / 1 | верх диапазона, RPE 10 | `hold` ×4 | — |
| `l05_knee_pain` | p04 Мария | `pl_p04_balanced` / 1 | `pain=true`, локация «колено», `knee_load` | `replace` ×2 + без повышений | `see_doctor` |
| `l06_low_readiness` | p05 Дмитрий | `pl_p05_balanced` / 1 | сон 2, крепатура 5, энергия 2 | `decrease_weight` ×5 (−10%) | `deload_week` |
| `l07_gap_8_days` | p07 Елена | `pl_p07_balanced` / 1 | `last_log_at` 8 дней назад | `decrease_weight` + `change_sets` ×4 | `return_week` |
| `l08_two_fails_history` | p08 Павел | `pl_p08_balanced` / 1 | `consecutive_failures=2` + очередная неудача | `deload` (жим гантелей), остальные — без повышения | `deload_week` |
| `l09_plateau_3weeks` | p06 Сергей | `pl_p06_intense` / 1 | `stagnant_weeks=3`, e1RM не растёт | `rotate_reps` или `replace` (жим штанги) + рост остальных | — |

## 2. Общие свойства (все 9 сценариев)

1. `AdaptationResult.next_day` — валидный `WorkoutDay`: 4–8 упражнений, без дублей `exercise_id`,
   все `exercise_id` существуют в `data/exercises.json`.
2. `summary` — непустая строка на русском, перечисляет изменения (без LLM, шаблон).
3. `flags` — список строк; в сценариях без флагов (`l01`–`l04`, `l09`) список пуст.
4. `citations` — непустой список id документов KB (все id существуют в `data/kb/**`), тематически
   связанных со сценарием (ориентиры: `l01`/`l02` → `progressive_overload`, `double_progression`;
   `l03`/`l04` → `rir_rpe`; `l05` → `knee_safety`, `pain_red_flags`; `l06` → `sleep`, `deload`,
   `stress_and_recovery`; `l07` → `missed_workouts_and_illness`, `deload`; `l08` → `deload`, `plateau`;
   `l09` → `plateau`, `double_progression`).
5. `next_day` не содержит упражнений с тегами противопоказаний из травм профиля (для `l05` — нет
   `knee_load`) и не содержит упражнений, оборудование которых недоступно профилю
   (`equipment ⊆ profile.equipment`; `bodyweight` доступен всегда).
6. `PlanState` после `adapt`: `last_log_at = "2026-12-01"`; `exercise_states` содержит записи по
   упражнениям лога; `last_e1rm` обновлён по Epley (лучший подход); `last_weight_kg` — фактический
   рабочий вес из лога (вес, с которым выполнены подходы).
7. Ни один `Change` не имеет пустого `reason`.

## 3. l01_all_top_rpe7 — все подходы на верхней границе, RPE 7–8

Вход: `p01` (cut, beginner, 3 дня, зал), `pl_p01_balanced` день 1, `states/l01_all_top_rpe7.json`.
Readiness: сон 4, крепатура 2, энергия 4, стресс 2 (низкая готовность не срабатывает).

| Упражнение | Цель | Факт | `change_type` | Вес: было → стало | Обоснование шага |
|---|---|---|---|---|---|
| `barbell_back_squat` | 3×6–8 @ 60.0 | 8,8,8; RPE 7,7,8 (avg 7.33) | `increase_weight` | **60.0 → 65.0 кг** | низ (quads) +5; cap +10% = +6 ≥ 5 |
| `barbell_bench_press` | 4×6–8 @ 40.0 | 8,8,8,8; RPE 7,7,7,8 (avg 7.25) | `increase_weight` | **40.0 → 42.5 кг** | верх (chest) +2.5; cap +4 |
| `dumbbell_bench_press` | 3×8–12 @ 20.0 | 12,12,12; RPE 8,8,8 | `increase_weight` | **20.0 → 22.0 кг** | гантели +2; cap +10% = +2.0 (см. п. 12.1) |
| `lat_pulldown` | 3×8–12 @ 40.0 | 12,12,12; RPE 8,8,8 | `increase_weight` | **40.0 → 42.5 кг** | верх (back_lats) +2.5; cap +4 |

- `reason` каждого изменения содержит RPE (7.3/7.25/8 или «RPE 7–8») и старый → новый вес
  (например, «60 → 65»). По примеру D-7 желательно указание «верх тела» / «низ» (в шаблоне A-2
  этих слов нет — см. п. 12.2).
- `flags` пуст; `next_day` = день 2 плана с обновлёнными весами для упражнений, которые в нём есть.
- `PlanState`: `consecutive_failures = 0`, `stagnant_weeks = 0`, `last_e1rm`: `barbell_back_squat`
  76.0, `barbell_bench_press` 50.7, `dumbbell_bench_press` 28.0, `lat_pulldown` 56.0;
  `last_weight_kg`: 60.0 / 40.0 / 20.0 / 40.0 (фактические веса лога).

## 4. l02_mid_range_rpe8 — повторы в середине диапазона, RPE 8

Вход: `p02` (cut, beginner, 3 дня, зал), `pl_p02_balanced` день 1.

| Упражнение | Цель | Факт | `change_type` | Вес | Цель по повторам |
|---|---|---|---|---|---|
| `leg_press` | 3×10–12 @ 80.0 | 11,11,11; RPE 8 | `increase_reps` | 80.0 без изменений | 11 → **12** |
| `dumbbell_bench_press` | 3×8–12 @ 16.0 | 10,10,10; RPE 8 | `increase_reps` | 16.0 без изменений | 10 → **11** |
| `lat_pulldown` | 3×8–12 @ 45.0 | 11,11,11; RPE 8 | `increase_reps` | 45.0 без изменений | 11 → **12** |
| `seated_cable_row` | 3×10–12 @ 40.0 | 11,11,11; RPE 8 | `increase_reps` | 40.0 без изменений | 11 → **12** |

- Свойства: `change_type = increase_reps`; вес не меняется; целевое число повторов = фактическое + 1
  и **не больше `rep_max` (12)**; ни одного `increase_weight`; `flags` пуст.
- `PlanState`: `consecutive_failures = 0`; `last_e1rm`: 109.3 / 21.3 / 61.5 / 54.7 (все больше
  стартовых `last_e1rm` — роста нет только у `stagnant_weeks`, он остаётся 0).
- Трактовка «+1 повтор к цели»: в фикстуре фактические повторы в середине диапазона, поэтому новая
  цель = факт + 1 (11→12, 10→11). Поле `Change` (`rep_max` / `target_reps`) AGENT фиксирует в
  `docs/agent_rules.md`; проверяются вес (не изменился), `new_value = old_value + 1`, `new_value ≤ 12`.

## 5. l03_missed_reps_rpe9 — часть подходов ниже `rep_min`, RPE 9–9.5

Вход: `p03` (bulk, intermediate, 4 дня, зал), `pl_p03_balanced` день 1.

| Упражнение | Цель | Факт | `change_type` | Вес: было → стало | Комментарий |
|---|---|---|---|---|---|
| `barbell_bench_press` | 4×6–10 @ 80.0 | 10, 9, **5, 4**; RPE 9, 9, 9, 9.5 (avg 9.125) | **`hold`** | 80.0 → 80.0 | `below_min=true` (5 и 4 < 6) → правило 5; цель 4×6–10 прежняя |
| `bent_over_barbell_row` | 4×6–10 @ 60.0 | 8,8,8,8; RPE 8 | `increase_reps` | 60.0 без изменений | цель 8 → 9 (≤ 10) |
| `lat_pulldown` | 3×8–12 @ 60.0 | 12,12,12; RPE 8 | `increase_weight` | **60.0 → 62.5 кг** | верх +2.5; cap +6 |
| `dumbbell_shoulder_press` | 3×8–12 @ 22.0 | 10,10,10; RPE 8 | `increase_reps` | 22.0 без изменений | цель 10 → 11 (≤ 12) |

- Главное свойство: для `barbell_bench_press` — `hold`, вес 80.0 кг и цель 6–10 не меняются,
  `reason` упоминает недобор повторов / высокий RPE; `increase_weight`/`increase_reps` для жима нет.
- `flags` пуст; изменения по остальным упражнениям не зависят от `hold` по жиму (правило 5 не входит
  в список предохранителей 2/6/8).
- `PlanState`: `barbell_bench_press.consecutive_failures` 0 → **1** (недобор повторов = неудача),
  у остальных 0; `last_e1rm` = 106.7 / 76.0 / 84.0 / 29.3.

## 6. l04_rpe10_all_top — верх диапазона, но RPE 10

Вход: `p09` (bulk, beginner, 3 дня, зал), `pl_p09_balanced` день 1.

| Упражнение | Цель | Факт | `change_type` | Вес |
|---|---|---|---|---|
| `barbell_back_squat` | 3×6–10 @ 40.0 | 10,10,10; RPE 10 | `hold` | 40.0 → 40.0 |
| `dumbbell_bench_press` | 3×8–12 @ 14.0 | 12,12,12; RPE 10 | `hold` | 14.0 → 14.0 |
| `lat_pulldown` | 3×8–12 @ 35.0 | 12,12,12; RPE 9.5,10,10 (avg 9.83) | `hold` | 35.0 → 35.0 |
| `seated_cable_row` | 3×10–12 @ 30.0 | 12,12,12; RPE 10,10,9.5 (avg 9.83) | `hold` | 30.0 → 30.0 |

- Свойства: все 4 изменения — `hold`; `avg_rpe ≥ 9.5` (правило 5), несмотря на `hit_top=true`;
  ни одного `increase_weight` / `increase_reps`; `reason` упоминает RPE 10 / высокую нагрузку;
  `flags` пуст.
- `PlanState`: `consecutive_failures = 0` (удержание из-за RPE 10 не считается неудачей);
  `stagnant_weeks = 0`; `last_e1rm` = 53.3 / 19.6 / 49.0 / 42.0.

## 7. l05_knee_pain — боль в колене, упражнения с `knee_load`

Вход: `p04` (maintain, intermediate, 4 дня, зал; в профиле `injuries: ["боль в колене (бег, глубокие приседания)"]`),
`pl_p04_balanced` день 1 (базовый план, составлен 2026-11-15 до обращения с болью), `states/l05_knee_pain.json`.

| Упражнение | Цель | Факт | `pain` / локация | Ожидание |
|---|---|---|---|---|
| `barbell_back_squat` (`knee_load`) | 4×6–8 @ 50.0 | 8,8,6,6; RPE 7,7,8,8 | `true` / «колено» | **`replace`**: упражнение не остаётся в плане; новый `exercise_id` без тега `knee_load`; вес не повышается |
| `leg_press` (`knee_load`) | 3×10–12 @ 90.0 | 12,12,10; RPE 8,8,8.5 | `true` / «колено» | **`replace`**: то же — новый `exercise_id` без `knee_load` |
| `romanian_deadlift` | 3×8–10 @ 50.0 | 10,10,10; RPE 8 | `false` | без повышения: `hold`/`no_change`, вес **50.0 → 50.0** (обычно было бы +5, но действует предохранитель `pain=true`) |
| `lying_leg_curl` | 3×10–15 @ 30.0 | 12,12,12; RPE 8 | `false` | без повышения: `hold`/`no_change`, вес **30.0 → 30.0** |

- `flags` содержит **`see_doctor`**; других флагов нет.
- В `changes` нет ни одного `increase_weight` и ни одного `increase_reps`.
- `reason` для замен содержит локацию «колено» и рекомендацию обратиться к врачу, если боль
  сохраняется (шаблон правила 1: «Боль в колено: упражнение заменено на {new}, повышение веса
  исключено. Если боль сохраняется — обратитесь к врачу.»); `summary` упоминает замену и врача.
- `next_day` не содержит упражнений с тегом `knee_load` (ни `barbell_back_squat`, ни `leg_press`,
  ни других `knee_load`-упражнений).
- Допустимые замены (любая из них, id существует в `exercises.json`, `contraindications` не содержит
  `knee_load`, оборудование доступно в зале): `barbell_hip_thrust`, `barbell_glute_bridge`,
  `glute_bridge`, `single_leg_glute_bridge`, `glute_kickback`, `cable_kickback`, `lying_leg_curl`,
  `seated_leg_curl`, `glute_ham_raise`, `pull_through` и т.п. (ягодицы / бицепсы бёдра).
  **Важно:** у `barbell_back_squat` и `leg_press` все `substitutes` в каталоге сами имеют `knee_load`
  (см. п. 12.7) — замена должна находиться поиском по каталогу с `exclude_load_tags=["knee_load"]`,
  а не только по списку `substitutes`.
- `PlanState`: `last_log_at = "2026-12-01"`; поведение `consecutive_failures` при `pain=true`
  фиксируется в `docs/agent_rules.md` (в фикстуре не проверяется).

## 8. l06_low_readiness — низкая готовность

Вход: `p05` (cut, beginner, 2 дня, дом: `dumbbell`, `bands`, `pullup_bar`, `bodyweight`),
`pl_p05_balanced` день 1. Readiness: **сон 2, крепатура 5, энергия 2**, стресс 4 → правило 2.

| Упражнение | Цель | Факт | `change_type` | Вес: было → стало (−10%) |
|---|---|---|---|---|
| `dumbbell_squat` | 3×8–12 @ 20.0 | 12,12,12; RPE 7 | `decrease_weight` | **20.0 → 18.0 кг** |
| `dumbbell_lunge` | 3×10–12 @ 20.0 | 12,12,12; RPE 7 | `decrease_weight` | **20.0 → 18.0 кг** |
| `one_arm_dumbbell_row` | 3×8–12 @ 20.0 | 12,12,12; RPE 7 | `decrease_weight` | **20.0 → 18.0 кг** |
| `dumbbell_shoulder_press` | 3×8–12 @ 10.0 | 12,12,12; RPE 7 | `decrease_weight` | **10.0 → 9.0 кг** |
| `dumbbell_bicep_curl` | 3×10–12 @ 10.0 | 12,12,12; RPE 7 | `decrease_weight` | **10.0 → 9.0 кг** |

- `flags` содержит **`deload_week`**.
- Ни одного `increase_weight` / `increase_reps`, хотя все подходы на верхней границе при RPE 7
  (предохранитель правила 2).
- `reason`/`note`/`summary` упоминают низкую готовность (сон/крепатура/энергия), снижение на 10% и
  ограничение **RPE ≤ 7** на тренировку.
- `PlanState`: `last_deload_at = "2026-12-01"`, `last_log_at = "2026-12-01"`,
  `consecutive_failures = 0`.

## 9. l07_gap_8_days — перерыв 8 дней, возврат

Вход: `p07` (maintain, beginner, 3 дня, дом: `bands`, `dumbbell`, `bodyweight`; dietary:
`vegetarian`, `lactose_free`), `pl_p07_balanced` день 1, `states/l07_gap_8_days.json`
(`last_log_at = "2026-11-23"` → `days_since_last_log = 8 > 7`).

| Упражнение | Цель | Факт | Вес: было → стало (−10%) | Подходы: было → стало (−1) |
|---|---|---|---|---|
| `dumbbell_squat` | 3×8–12 @ 20.0 | 12,12,12; RPE 7,8,8 | **20.0 → 18.0 кг** | **3 → 2** |
| `one_arm_dumbbell_row` | 3×8–12 @ 10.0 | 12,12,12; RPE 8 | **10.0 → 9.0 кг** | **3 → 2** |
| `dumbbell_shoulder_press` | 3×8–12 @ 10.0 | 12,12,12; RPE 8 | **10.0 → 9.0 кг** | **3 → 2** |
| `dumbbell_bicep_curl` | 3×10–12 @ 10.0 | 12,12,12; RPE 8 | **10.0 → 9.0 кг** | **3 → 2** |

- `flags` содержит **`return_week`**.
- Для каждого упражнения: `change_type` `decrease_weight` (вес −10%) и `change_sets` (подходы 3 → 2) —
  допустимо как две записи `Change` или одна комбинированная; проверяются итоговые значения в
  `next_day`: вес = 0.9 × старый, подходы = старые − 1.
- Ни одного `increase_weight` / `increase_reps`, несмотря на все подходы на верхней границе при RPE 8
  (правило 8 имеет приоритет над правилом 3/4 как предохранитель возврата).
- `reason`/`summary` упоминают перерыв 8 дней / возврат после перерыва, снижение на 10% и −1 подход,
  и что на первую неделю прогрессия не назначается (без повышений).
- `PlanState`: `last_log_at = "2026-12-01"`; `consecutive_failures = 0`.

## 10. l08_two_fails_history — две неудачи подряд по упражнению

Вход: `p08` (cut, intermediate, 4 дня, зал; `injuries: ["боль в пояснице"]`), `pl_p08_balanced` день 1,
`states/l08_two_fails_history.json`: у `dumbbell_bench_press` `consecutive_failures = 2`,
`last_e1rm = 26.0`, `last_weight_kg = 20.0`. Readiness: 3/3/3/3 (правило 2 не срабатывает).

| Упражнение | Цель | Факт | Ожидание |
|---|---|---|---|
| `dumbbell_bench_press` | 4×8–12 @ 20.0 | 9, 8, **6, 5**; RPE 9, 9, 9.5, 9.5 (avg 9.25) | **`deload`**: **20.0 → 18.0 кг** (−10%), RPE ≤ 7 на одну неделю; `reason` про две неудачи подряд / разгрузку; после недели — возврат к 20.0 кг |
| `lat_pulldown` | 3×8–12 @ 50.0 | 12,12,12; RPE 7,7,8 | без повышения: `hold`/`no_change`, вес **50.0 → 50.0** |
| `seated_cable_row` | 3×10–12 @ 45.0 | 12,12,12; RPE 8 | без повышения: `hold`/`no_change`, вес **45.0 → 45.0** |
| `dumbbell_shoulder_press` | 3×8–12 @ 14.0 | 12,12,12; RPE 8 | без повышения: `hold`/`no_change`, вес **14.0 → 14.0** |

- `flags` содержит **`deload_week`**.
- `deload` применяется **только** к `dumbbell_bench_press`; остальные три упражнения не получают
  `increase_weight` / `increase_reps` (предохранитель правила 6: разгрузка сработала → повышений веса
  нет ни по одному упражнению, хотя обычно 12/12/12 при RPE 7–8 дали бы повышение).
- `PlanState`: `dumbbell_bench_press.consecutive_failures` 2 → **3** (≥ 2), `stagnant_weeks = 0`,
  `last_e1rm = 26.0`; у остальных `consecutive_failures = 0`; `last_deload_at = "2026-12-01"`,
  `last_log_at = "2026-12-01"`.
- **Важно для A-4:** в таблице A-2 правило 5 (`below_min → hold`) стоит выше правила 6
  (`consecutive_failures ≥ 2 → deload`). В `l08` у жима гантелей `below_min=true`, поэтому правило 6
  должно проверяться раньше правила 5 (или правило 5 не применяется при `consecutive_failures ≥ 2`),
  иначе сценарий даст `hold` вместо `deload` (см. п. 12.4).

## 11. l09_plateau_3weeks — плато 3 недели

Вход: `p06` (bulk, advanced, 5 дней, зал), `pl_p06_intense` день 1 (Push),
`states/l09_plateau_3weeks.json`: у `barbell_bench_press` `stagnant_weeks = 3`, `last_e1rm = 114.0`,
`last_weight_kg = 90.0`, `consecutive_failures = 0`.

| Упражнение | Цель | Факт | `change_type` | Вес: было → стало |
|---|---|---|---|---|
| `barbell_bench_press` | 4×5–8 @ 90.0 | 8,8,8,8; RPE 9, 9, 9.5, 9.5 (avg 9.25); e1RM = 114.0 = `last_e1rm` | **`rotate_reps`** или **`replace`** | 90.0 **не повышается** |
| `incline_dumbbell_press` | 3×8–12 @ 30.0 | 12,12,12; RPE 8 | `increase_weight` | **30.0 → 32.0 кг** (гантели +2; cap +3) |
| `cable_lateral_raise` | 3×12–15 @ 10.0 | 15,15,15; RPE 8 | `increase_weight` | **10.0 → 11.0 кг** (верх +2.5, но cap +10% = +1.0) |
| `triceps_pushdown` | 3×10–12 @ 30.0 | 12,12,12; RPE 8 | `increase_weight` | **30.0 → 32.5 кг** (верх +2.5; cap +3) |
| `rope_pushdown` | 3×10–12 @ 25.0 | 12,12,12; RPE 8 | `increase_weight` | **25.0 → 27.5 кг** (верх +2.5; cap +2.5) |

- Для `barbell_bench_press` недопустимы `increase_weight` и `increase_reps`; допустимы:
  - `rotate_reps`: новая схема повторов отличается от 5–8 (например, 8–12, 10–12 или 10–15),
    `reason` вида «Плато 3 недели: меняем схему {old} → {new}, чтобы дать новый стимул.»; вес штанги
    при этом не увеличивается (может быть снижен под новую схему);
  - `replace`: новый `exercise_id` — вариация жима из `substitutes` (`close_grip_bench_press`,
    `chest_dips`, `dumbbell_floor_press`, `decline_barbell_bench_press`) или иная вариация жима из
    каталога, доступная в зале; `reason` упоминает плато 3 недели; вес 90.0 не повышается.
- `flags` пуст.
- `PlanState`: `stagnant_weeks` у `barbell_bench_press` остаётся ≥ 3 либо сбрасывается после ротации
  (AGENT фиксирует в `docs/agent_rules.md`); `last_e1rm = 114.0`; у остальных `last_e1rm` = 42.0 /
  15.0 / 42.0 / 35.0, `consecutive_failures = 0`.

## 12. Точки для согласования с AGENT (A-2 / A-4 / A-5)

1. **Шаг для гантелей и cap +10% (`l01`, `dumbbell_bench_press`):** в A-2 «гантели +2 кг», в примере
   D-7 — «20 → 22.5 кг». Но cap «шаг не больше +10% текущего веса» для 20 кг даёт максимум +2.0 кг,
   поэтому оба прочтения сходятся к **22.0 кг**; 22.5 кг нарушает cap. Ожидание: 20.0 → 22.0.
2. **Текст `reason` для повышения веса:** шаблон A-2 («Все подходы на верхней границе при RPE {r}:
   повышаем вес {old} → {new} кг.») не содержит «верх тела»/«низ», хотя пример D-7 упоминает
   «причина содержит “верх тела”». Фикстуры проверяют числа и RPE; если AGENT добавляет
   «верх тела»/«низ» в `reason` — это не ломает проверки.
3. **`increase_reps` (`l02`, `l03`):** новая цель = факт + 1 в пределах `rep_max`; имя поля `Change`
   (`rep_max` / `target_reps`) — на усмотрение AGENT.
4. **Приоритет правил 5 и 6 (`l08`):** `below_min` одновременно является признаком неудачи; при
   `consecutive_failures ≥ 2` должно срабатывать правило 6 (`deload`), а не правило 5 (`hold`).
5. **Приоритет правила 8 (`l07`):** перерыв > 7 дней должен отменять повышения правила 3/4 (возврат
   с −10% весом и −1 подходом), хотя в логе все подходы на верхней границе при RPE ≤ 8.
6. **`l03` и `below_min`:** при `below_min=true` и `avg_rpe ≤ 9` правило 4 (`increase_reps`) не должно
   срабатывать раньше правила 5 (`hold`). В фикстуре `avg_rpe = 9.125 > 9`, что дополнительно снимает
   неоднозначность.
7. **Замены при боли в колене (`l05`):** все `substitutes` для `barbell_back_squat` и `leg_press` в
   каталоге имеют тег `knee_load`; `substitute_exercise(reason="pain", exclude_load_tags=["knee_load"])`
   должен искать по каталогу (ягодицы/бицепсы бёдра), а не только по списку `substitutes`.
8. **`last_weight_kg` в `PlanState`:** в фикстурах — фактический рабочий вес из лога (например, 60.0
   в `l01` для приседа, а не новый целевой 65.0).
9. **`next_day`:** в фикстурах лог всегда `day_index = 1`, поэтому `next_day` — следующий день плана
   (день 2; для 2-дневного плана `p05` — день 2, для `l05` — Upper A). Замены/веса для упражнений
   дня 1 видны в `changes`; `next_day` не должен содержать запрещённых упражнений.
10. **`consecutive_failures` при `hold` из-за RPE 10 (`l04`) и при `pain` (`l05`):** в фикстурах
    ожидается 0 для `l04`; для `l05` поведение не проверяется.
