# Handoff DATA → команда gym-ai (`data-v1.0`)

Готовый текст для комментария в issue (D-8, п. 5): список артефактов, команды пересборки,
известные пробелы и что осталось на стороне других ролей.

## Артефакты

| Задача | Артефакты |
|---|---|
| D-1 | `data/raw/exercises_raw.json` (897 записей free-exercise-db), `docs/data_sources.md`, `scripts/download_exercises.py` |
| D-2 | `data/exercises.json` (161 упражнение, 4–7 шагов техники, ≥2 замены), `data/manual/selected_exercises.json`, `data/source_cache/translations.json`, `scripts/build_exercises.py` |
| D-3 | `data/taxonomy.json`, `data/synonyms_ru.json` (151 query_term, 129 exercise_aliases), `scripts/validate_taxonomy.py` |
| D-4 | `data/kb/**` (33 документа: training 14, safety 5, recovery 4, nutrition 10; 400–478 слов), `data/kb/README.md`, `docs/kb_guide.md` |
| D-5 | `data/products.json` (50 продуктов на 100 г), `data/meals.json` (30 блюд: 9/8/8/5), `scripts/build_meals.py` |
| D-6 | `data/eval/retrieval_queries.json` (65 запросов, 269 суждений), `reports/retrieval_eval_protocol.md` |
| D-7 | `data/fixtures/profiles/p01…p10.json`, `data/fixtures/plans/pl_p0X_*.json` (9), `data/fixtures/logs/l01…l09*.json`, `data/fixtures/states/l01…l09*.json`, `data/fixtures/README.md`, `data/fixtures/expected.md` |
| K-3 | `data/seed/` — `exercises.json` (20), `kb/` (5 мини-документов), `products.json` (10), `meals.json` (6), `profiles.json` (2), `logs.json` (2), `toy_queries.json` (10), `README.md` |
| D-8 | `scripts/validate_data.py`, `tests/test_data.py` (11 тестов, stdlib unittest), `docs/DATA_CARD.md`, этот файл |

## Команды пересборки и проверки (из корня репозитория)

```bash
python scripts/download_exercises.py      # сырьё каталога (интернет; уже в data/raw/)
python scripts/build_exercises.py --offline   # каталог упражнений из кэша переводов (байт-в-байт)
python scripts/build_meals.py             # пересчёт КБЖУ и тегов блюд (--check — только проверка)
python scripts/validate_taxonomy.py       # таксономия + словарь синонимов
python scripts/validate_data.py           # полная валидация data-v1.0 + seed (код 1 при ошибках)
python -m unittest tests.test_data -v     # тесты валидатора (stdlib)
```

Внешних зависимостей нет — только стандартная библиотека Python 3.10+ (проверено на 3.12).
`build_exercises.py` без `--offline` обращается к Google Translate только для новых строк.

## Что осталось сделать другим ролям

- **AGENT (K-1):** подключить `python scripts/validate_data.py` в CI job `data-validate`;
  поставить git-тег `data-v1.0` (в рабочем каталоге нет git — коммиты и тег не создавались).
- **AGENT (K-2):** прогнать фикстуры и seed через pydantic-модели `src/gym_ai/schemas.py`
  (файла ещё нет; валидатор проверяет те же поля вручную).
- **AGENT (A-2/A-4/A-5/A-9):** подтвердить, что фикстур достаточно, и зафиксировать в
  `docs/agent_rules.md` спорные места (подробно — `data/fixtures/expected.md`, раздел 12):
  1. шаг для гантелей: +2 кг и cap +10% → жим гантелей 20 → **22.0** кг (пример D-7 с 22.5
     нарушает cap);
  2. в шаблоне `reason` A-2 нет слов «верх тела»/«низ» (пример D-7 их упоминает) —
     фикстуры проверяют числа и RPE, а не формулировку;
  3. `increase_reps`: новая цель = факт + 1 в пределах `rep_max`;
  4. приоритет правил: 6 (`deload` при `consecutive_failures ≥ 2`) важнее 5 (`hold`) —
     иначе `l08` даст `hold` вместо `deload`;
  5. правило 8 (`return` после перерыва > 7 дней) отменяет повышения правила 3/4 (`l07`);
  6. `substitute_exercise(reason="pain", exclude_load_tags=["knee_load"])` должен искать
     по каталогу, а не только по `substitutes`: у `barbell_back_squat` и `leg_press` все
     замены в каталоге сами имеют `knee_load` (`l05`);
  7. `last_weight_kg` в `PlanState` — фактический вес из лога (не новый целевой);
  8. `consecutive_failures` при `hold` из-за RPE 10 (`l04`) — 0.
- **RAG (R-2/D-6):** кросс-проверка ≥13 запросов golden set (20%) на адекватность разметки;
  замечания — правками в `data/eval/retrieval_queries.json` + `validate_data.py`.
- **RAG (R-1…R-3, R-8):** индекс на `data/` и `data/seed/`; замер Recall@k, MRR@10, nDCG@10
  по `reports/retrieval_eval_protocol.md` (цели: Recall@5 ≥ 0.80, MRR@10 ≥ 0.65,
  nDCG@10 ≥ 0.65).

## Известные пробелы

- Техника упражнений — машинный перевод инструкций free-exercise-db (Google Translate gtx)
  с автоматическим сжатием до 4–7 шагов; названия/алиасы — ручные. Возможны неточности
  терминологии; вычитка приветствуется.
- У `barbell_back_squat` и `leg_press` нет замен без `knee_load` среди `substitutes` —
  безопасные варианты (ягодицы/бицепсы бёдер) ищутся по каталогу с фильтром.
- `kettlebell_overhead_extension`: в источнике нет изображений, `media_url` пустой.
- 11 повторов алиасов между карточками упражнений (словарь `synonyms_ru.json` разрешает
  конфликты однозначно).
- `data/seed/logs.json` ссылается на `plan_id` `seed_plan_s01`/`seed_plan_s02` — планы
  генерирует mock-планировщик K-2.
- Валидатор проверяет структуру и согласованность, но не смысловую точность переводов,
  KB и разметки golden set.
