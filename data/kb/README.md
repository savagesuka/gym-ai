# База знаний gym-ai (`data/kb/`)

33 документа в 4 категориях. Формат: YAML front-matter (`id`, `title`, `category`,
`goals[]`, `levels[]`, `tags[]`, `sources[]`) + тело 400–800 слов с H2-секциями
(одна мысль — одна секция, будущий чанк для RAG). Правила написания и чанкования —
`docs/kb_guide.md`. Валидация — `python scripts/validate_data.py`.

## Состав

| Категория | Документов | id |
|---|---|---|
| `training/` | 14 | full_body_2_3_days, upper_lower_4_days, ppl_5_6_days, home_workout_no_equipment, home_workout_dumbbells_bands, beginner_first_month, progressive_overload, double_progression, rir_rpe, deload, plateau, warmup, cardio_and_steps, stretching_mobility |
| `safety/` | 5 | breathing_and_bracing, lower_back_safety, knee_safety, shoulder_safety, pain_red_flags |
| `recovery/` | 4 | sleep, stress_and_recovery, soreness, missed_workouts_and_illness |
| `nutrition/` | 10 | energy_balance, bmr_tdee_formulas, cutting_guide, bulking_guide, maintenance_guide, protein_fats_carbs, meal_timing, hydration, special_diets, meal_prep_tips |

## Матрица покрытия «тема × цель × уровень»

Обозначения: **★** — документ прямо адресован цели/уровню (указан в `goals`/`levels`),
**✓** — документ применим (универсальный, подходит для любой цели/уровня).

### Цели

| Документ | cut | maintain | bulk | beginner | intermediate | advanced |
|---|---|---|---|---|---|---|
| training/full_body_2_3_days | ✓ | ✓ | ✓ | ★ | ★ | ✓ |
| training/upper_lower_4_days | ✓ | ✓ | ✓ | ✓ | ★ | ★ |
| training/ppl_5_6_days | ★ | ★ | ★ | ✓ | ★ | ★ |
| training/home_workout_no_equipment | ★ | ★ | ★ | ★ | ★ | ✓ |
| training/home_workout_dumbbells_bands | ★ | ★ | ★ | ★ | ★ | ✓ |
| training/beginner_first_month | ★ | ★ | ★ | ★ | ✓ | ✓ |
| training/progressive_overload | ★ | ★ | ★ | ★ | ★ | ★ |
| training/double_progression | ★ | ★ | ★ | ★ | ★ | ✓ |
| training/rir_rpe | ★ | ★ | ★ | ★ | ★ | ★ |
| training/deload | ★ | ★ | ★ | ★ | ★ | ★ |
| training/plateau | ★ | ★ | ★ | ✓ | ★ | ★ |
| training/warmup | ★ | ★ | ★ | ★ | ★ | ★ |
| training/cardio_and_steps | ★ | ★ | ★ | ★ | ★ | ★ |
| training/stretching_mobility | ★ | ★ | ★ | ★ | ★ | ★ |
| safety/breathing_and_bracing | ★ | ★ | ★ | ★ | ★ | ★ |
| safety/lower_back_safety | ★ | ★ | ★ | ★ | ★ | ★ |
| safety/knee_safety | ★ | ★ | ★ | ★ | ★ | ★ |
| safety/shoulder_safety | ★ | ★ | ★ | ★ | ★ | ★ |
| safety/pain_red_flags | ★ | ★ | ★ | ★ | ★ | ★ |
| recovery/sleep | ★ | ★ | ★ | ★ | ★ | ★ |
| recovery/stress_and_recovery | ★ | ★ | ★ | ★ | ★ | ★ |
| recovery/soreness | ★ | ★ | ★ | ★ | ★ | ★ |
| recovery/missed_workouts_and_illness | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/energy_balance | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/bmr_tdee_formulas | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/cutting_guide | ★ | | | ★ | ★ | ★ |
| nutrition/bulking_guide | | | ★ | ★ | ★ | ★ |
| nutrition/maintenance_guide | | ★ | | ★ | ★ | ★ |
| nutrition/protein_fats_carbs | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/meal_timing | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/hydration | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/special_diets | ★ | ★ | ★ | ★ | ★ | ★ |
| nutrition/meal_prep_tips | ★ | ★ | ★ | ★ | ★ | ★ |

### Проверка «нет дыр»

- **cut**: training — full_body, upper_lower, ppl, home×2, beginner_first_month, progressive_overload, double_progression, rir_rpe, deload, plateau, warmup, cardio_and_steps, stretching_mobility; nutrition — energy_balance, bmr_tdee_formulas, cutting_guide, protein_fats_carbs, meal_timing, hydration, special_diets, meal_prep_tips; safety/recovery — все 9.
- **maintain**: те же training-документы + nutrition/maintenance_guide, energy_balance, bmr_tdee_formulas, protein_fats_carbs, meal_timing, hydration, special_diets, meal_prep_tips.
- **bulk**: те же training-документы + nutrition/bulking_guide, energy_balance, bmr_tdee_formulas, protein_fats_carbs, meal_timing, hydration, special_diets, meal_prep_tips.
- **beginner**: есть вводные документы (beginner_first_month, full_body_2_3_days, home_workout_no_equipment, home_workout_dumbbells_bands) и все safety/recovery/nutrition-основы.
- **intermediate / advanced**: upper_lower_4_days, ppl_5_6_days, plateau, double_progression, rir_rpe, deload + продвинутые нюансы в nutrition/safety/recovery.

## Источники

См. `docs/data_sources.md` (раздел 2). Каждый документ содержит ссылки в `sources[]`;
формулировки авторские, без копирования текстов источников. База знаний — не
медицинский справочник: в safety-документах есть блок «Когда остановиться и
обратиться к врачу».
