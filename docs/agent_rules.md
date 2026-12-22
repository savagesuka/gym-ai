# Правила адаптации и планирования (A-2)

Единый источник истины для `src/gym_ai/agent/adaptation.py` и `planner.py`. Все числа и
решения о нагрузке — в детерминированном коде; LLM используется только для формулировок
(и не обязателен). Правила согласованы с `data/fixtures/expected.md` (включая раздел 12).

## 1. Входы адаптации

`adapt(log: WorkoutLog, plan: WeekPlan, state: PlanState, profile: UserProfile, retrieval, llm=None, history=None)`
→ `AdaptationResult` (`next_day`, `changes`, `summary`, `flags`, `citations`).

- `WorkoutLog`: `day_index`, `date`, `entries` (`target_sets`, `target_rep_min`, `target_rep_max`,
  `target_weight_kg`, `sets[]` с `weight_kg/reps/rpe/done`, `pain`, `pain_location`), `readiness`
  (1–5).
- `PlanState` (мутируется): `last_deload_at`, `last_log_at`, `exercise_states` по `exercise_id`
  (`consecutive_failures`, `stagnant_weeks`, `last_e1rm`, `last_weight_kg`).
- `history` — прошлые логи пользователя (для повторов боли).

Вычисляемые величины по упражнению:
- `done` = подходы с `done=true`; `sets_done = len(done)`; `all_sets_done = sets_done >= target_sets`;
- `hit_top = все done.reps >= target_rep_max`; `below_min = есть done.reps < target_rep_min`;
- `avg_rpe = среднее RPE по done` (если RPE не указан — трактуем как 8.0);
- `e1RM = вес × (1 + повторы / 30)` (Epley, округление до 0.1); берётся максимум по подходам;
- `actual_weight = максимальный вес среди done` (для собственного веса — `None`);
- `gap_days = log.date − state.last_log_at` (дни).

## 2. Приоритет режимов (сверху вниз, срабатывает первый)

### 2.1 Боль (`pain=true` хотя бы в одном упражнении)
1. Для упражнений с `pain=true`: `replace` через `retrieval.substitute_exercise(exercise_id,
   reason=<knee_pain|lower_back_pain|shoulder_pain|wrist_pain|pain>, constraints=...)`, где
   `exclude_load_tags` = теги травм профиля + теги локации боли (`колен→knee_load`,
   `поясниц→lower_back_load`, `плеч→shoulder_overhead`, `запяст→wrist_load`);
   `include_equipment = profile.equipment`, `exclude_ids = [old] + упражнения того же дня`,
   `home_context = training_place == "home"`.
2. Для остальных упражнений лога — `hold` с прежним весом («нагрузку не повышаем»).
3. `flags += see_doctor`; в `reason` и `summary` — локация и рекомендация врача.
4. `next_day`: заменить упражнения с теми же id; удалить/заменить любые упражнения с
   запрещёнными тегами нагрузки (санитизация).
5. Прогрессия не назначается ни по одному упражнению.
6. Если локация боли повторяется в `history` — в `summary` добавляется «Боль … повторяется —
   обратитесь к врачу и не тренируйте эту зону до консультации».

### 2.2 Низкая готовность (`sleep_quality ≤ 2` или `energy ≤ 2` или `soreness ≥ 4`)
- Каждое упражнение лога: `decrease_weight` −10% (`round(weight × 0.9, 1)`), если вес известен;
  иначе `hold` с пометкой RPE ≤ 7.
- `flags += deload_week`; `state.last_deload_at = log.date`.
- `next_day`: вес всех упражнений с известным весом ×0.9.
- Повышения запрещены. `consecutive_failures` не увеличиваются.

### 2.3 Возврат после перерыва (`gap_days > 7`)
- Каждое упражнение лога: `decrease_weight` −10% (если вес известен) и `change_sets`
  `sets → max(1, sets − 1)` — две записи `Change` (или одна, если веса нет).
- `flags += return_week`; `last_deload_at` НЕ меняется.
- `next_day`: всем упражнениям вес ×0.9 (если известен) и `sets → max(1, sets − 1)`.
- В `reason`/`summary`: «Перерыв N дней», «возврат», −10%, −1 подход, «прогрессия не назначается».

### 2.4 Обычный режим
Проверяется по каждому упражнению; приоритет:

| # | Условие | Действие (`change_type`) | Поля / числа |
|---|---|---|---|
| 1 | `prev.consecutive_failures ≥ 2` И текущая неудача (`below_min` или не все подходы) | `deload` | вес ×0.9; `flags += deload_week`; `state.last_deload_at = log.date`; глобальный предохранитель: остальным упражнениям — только `hold` |
| 1б | `(log.date − last_deload_at) ≥ 28 дней` | `deload` | −10% всем; `flags += deload_week` |
| 2 | `all_sets_done` и `hit_top` и `avg_rpe ≤ 8` | `increase_weight` | верх тела +2.5 кг; низ +5 кг; гантели +2 кг; шаг ≤ +10% текущего веса; округление вниз до 0.5 кг. `target_weight_kg is None`: bodyweight → `increase_reps`, иначе `hold` «подберите вес» |
| 3 | `all_sets_done` и не `hit_top` и не `below_min` и `avg_rpe ≤ 9` | `increase_reps` | новая цель `target_reps = min(rep_max, min(выполненные повторы) + 1)`; вес не меняется. `old_value` = фактический минимум повторов, `new_value` = новая цель |
| 4 | `prev.stagnant_weeks ≥ 3` (и не сработали 2–3) | `rotate_reps` | смена диапазона: `rep_max ≤ 8 → 8-12`; иначе `5-8`; вес не повышается; `stagnant_weeks` сбрасывается в 0 |
| 5 | иначе (`below_min`, `avg_rpe ≥ 9.5`, не все подходы, `hit_top` при RPE > 8) | `hold` | вес/цель прежние; причина с RPE или недобором повторов |

Детали:
- «Верх тела» = `chest, back_lats, back_upper, lower_back, shoulders_*, biceps, triceps, forearms`;
  «низ» = `quads, hamstrings, glutes, calves`. Приоритет: если в оборудовании есть `dumbbell` —
  шаг 2 кг (даже для ног); иначе низ +5, верх +2.5.
- Округление нового веса: `floor(min(old+step, old×1.10)×2)/2`; если вес не вырос — `increase_reps`.
- `target_weight_kg is None` и bodyweight: при `hit_top` — `increase_reps` к `min(rep_max, факт+1)`,
  если факт+1 ≤ `rep_max`; иначе `hold`.
- Любая `increase_weight`/`increase_reps`/`rotate_reps` сбрасывает `stagnant_weeks` в 0.
- Если в сессии сработал `deload` (личный или календарный) — остальные упражнения получают
  `hold` (глобальный предохранитель, как в `l08`).

## 3. Обновление `PlanState`

- `last_log_at = log.date` (все режимы); `last_deload_at` — только при `deload`/низкой готовности.
- `consecutive_failures`: неудача = `below_min` или `sets_done < target_sets`.
  - обычный режим: неудача → `prev + 1`, иначе `0`;
  - низкая готовность/возврат: `0` (если все подходы), боль: не меняется.
- `stagnant_weeks`:
  - обычный режим: при неудаче — без изменений; иначе если `max_e1rm ≤ prev.last_e1rm + 0.05` →
    `prev + 1`, иначе `0`; после `rotate_reps`/`increase_*` — `0`;
  - низкая готовность/возврат/боль: без изменений.
- `last_e1rm = max(prev.last_e1rm, текущий max_e1rm)` (если e1RM есть).
- `last_weight_kg = actual_weight` (фактический вес из лога, не новый целевой).
- `hold` из-за высокого RPE (без недобора) НЕ считается неудачей (`l04`: failures=0).

## 4. Применение к `next_day` и плану

- `next_day` = следующий день плана после `log.day_index` (после последнего — первый).
- `Change` применяется к упражнениям `next_day` с тем же `exercise_id`:
  - `increase_weight/decrease_weight/deload` → `target_weight_kg = new_value`;
  - `increase_reps` → `target_reps = new_value`;
  - `change_sets` → `sets = new_value`;
  - `rotate_reps` → `rep_min/rep_max` из `new_value` (`"8-12"`), `target_reps = None`;
  - `replace` → `exercise_id/name_ru/technique_short` нового упражнения, вес `None`, note о подборе веса.
- Фасад дополнительно применяет `changes` ко всем дням плана (`apply_changes_to_plan`) — прогрессия
  сохраняется к следующему повтору упражнения (в следующей неделе).
- `summary` — шаблон на русском, перечисляет изменения/флаги; `citations` — id KB-документов:
  - боль → `pain_red_flags` + (`knee_safety`/`lower_back_safety`/`shoulder_safety`);
  - низкая готовность → `sleep`, `deload`, `stress_and_recovery`;
  - возврат → `missed_workouts_and_illness`, `deload`;
  - прогрессия → `progressive_overload`, `double_progression` (+ `rir_rpe` при hold);
  - плато/делоад → `deload`, `plateau`, `double_progression`;
  - только hold → `rir_rpe`.

## 5. Особые случаи (A-5)

- **Пропуск тренировки без перерыва** (`shift_days_after_missed(plan, day_index)`): пропущенный
  день переносится в конец недели, оставшиеся дни сдвигаются и перенумеровываются; веса не меняются.
- **Болезнь/перерыв в чате** (`apply_return_protocol(plan, days_gap)`): −10% вес и −1 подход
  всем упражнениям плана на первую неделю; `flags`/`summary` — про возврат.
- **Плато**: `stagnant_weeks ≥ 3` → `rotate_reps` (или `replace` вариации через retrieval);
  повторно не чаще чем раз в 3 недели (сброс счётчика).
- **Повторяющаяся боль**: та же локация в `history` → усиленное предупреждение в `summary` и
  `see_doctor`.

## 6. Планировщик (A-3/A-6)

- Сплит: 2 дня — Full Body A/B; 3 — Full Body A/B/C (beginner) или Upper/Lower/Full
  (intermediate+); 4 — Upper/Lower×2; 5 — Upper/Lower/Push/Pull/Legs; 6 — PPL×2.
- Beginner при >3 днях: план строится на выбранные дни, в `summary` — рекомендация 2–3 дней.
- Слоты дня — из `SLOTS` (`squat, hinge, lunge, horizontal_push/pull, vertical_push/pull,
  quads_iso, ham_iso, glutes, calves, chest_iso, biceps, triceps, shoulders_side/rear, core`).
  Кандидаты: `find_exercises(slot.query, SearchFilters(include_muscles, include_equipment=profile.equipment,
  exclude_load_tags=травмы, difficulty_max=уровень, home_context=place=="home"), k=8)`.
- Объёмы: подходы 3 (advanced 4); варианты: conservative ×0.8 и RIR+1, intense ×1.15 и RIR−1
  (clamp 2–5 подходов, RIR 1–4). Повторы: cut 10–12/12–15, maintain 8–12/10–12, bulk 6–10/8–12
  (базовые/изоляция). Отдых: squat/hinge 150 с, базовые 120 с, изоляция 60 с.
- Первая неделя: `target_weight_kg = null`, `target_reps = null`, note про подбор веса по RIR 3–4
  (bodyweight — «Собственный вес»).
- LLM: `generate_structured(prompt, WeekPlan)`; в промпте — профиль, правила, KB-сниппеты,
  кандидаты и валидный черновик JSON. Проверка `validate_generated_plan`: дни 1..N, 4–8 упражнений,
  без дублей, id ∈ кандидаты ∪ каталог, нет запрещённых тегов/оборудования, `target_weight_kg=null`,
  `sets 2–5`, `rep 5..20`, `rest 30–300`, `rir 1–4`, citations ∈ KB. Ошибка → 1 repair-вызов
  (с перечнем ошибок), затем детерминированный fallback.
- `MockLLM` извлекает черновик из промпта (fenced JSON) — LLM-путь тестируется без ключей.

## 7. Решения по спорным местам из `data/fixtures/expected.md` §12

| Пункт DATA | Решение AGENT |
|---|---|
| 1. Гантели 20 → 22.5 vs cap 10% | `min(20+2, 20×1.10) = 22.0`; cap строгий, округление вниз до 0.5 |
| 2. «верх тела»/«низ» в `reason` | добавляем `(верх тела)` / `(низ тела)` / `(гантели, шаг 2 кг)` |
| 3. `increase_reps`: факт+1 | новая цель `min(rep_max, min(факт)+1)`; поле `Change.field = "target_reps"` |
| 4. Приоритет 6 (`deload`) над 5 (`hold`) в `l08` | `consecutive_failures ≥ 2` + неудача → `deload` проверяется раньше `hold`; остальные — `hold` |
| 5. Правило 8 (`return`) отменяет повышения (`l07`) | режим возврата проверяется до обычных правил, повышений нет |
| 6. `l03`: `below_min` и `avg_rpe=9.125` | `below_min` исключает `increase_reps`; → `hold` |
| 7. Замена при боли в колене | `substitute_exercise` с `exclude_load_tags=["knee_load"]`; fallback-поиск по `glutes/hamstrings`; квадрицепс-доминантные кандидаты отбрасываются |
| 8. `last_weight_kg` | фактический рабочий вес из лога, не новый целевой |
| 9. `next_day` | следующий день плана; изменения применяются к совпадающим id; фасад применяет `changes` ко всем дням плана |
| 10. `consecutive_failures` при RPE 10 | `hold` без `below_min` не увеличивает счётчик (`l04` → 0) |

## 8. Примеры

- `l01`: все подходы на верху, RPE 7–8 → `barbell_back_squat 60→65`, `barbell_bench_press 40→42.5`,
  `dumbbell_bench_press 20→22`, `lat_pulldown 40→42.5`.
- `l08`: у `dumbbell_bench_press` `consecutive_failures=2` + недобор → `deload 20→18`,
  остальные `hold` (`lat_pulldown 50→50` и т.д.), `flags=[deload_week]`.
- `l09`: `barbell_bench_press` (плато 3 недели) → `rotate_reps 5-8 → 8-12`, вес 90 не растёт;
  остальные растут: `incline_dumbbell_press 30→32`, `cable_lateral_raise 10→11` (cap),
  `triceps_pushdown 30→32.5`, `rope_pushdown 25→27.5`.
