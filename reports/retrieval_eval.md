# R-8 · Оценка retrieval, тюнинг и `retrieval-v1.0`

Дата: 2026-12-22. Golden set: `data/eval/retrieval_queries.json` v1.0 (65 запросов,
6 категорий), протокол — `reports/retrieval_eval_protocol.md`.
Индекс: `data-v1.0` (161 упражнение, 33 KB-документа, 238 KB-чанков, 399 векторов).
Метрики: Recall@5/10 (grade ≥ 1), MRR@10, nDCG@10 (graded 1/2), латентность поиска p50/p95.

Воспроизвести:

```bash
python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index
python scripts/eval_retrieval.py --index artifacts/index \
  --queries data/eval/retrieval_queries.json --mode hybrid \
  --json-out reports/retrieval_eval_hybrid.json
```

## Сравнение конфигураций

| Конфиг | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | p50, мс | p95, мс |
|---|---|---|---|---|---|---|
| dense, e5-small (k=10) | 0.679 | 0.753 | 0.918 | 0.766 | 13.5 | 86.3 |
| **hybrid (RRF), e5-small (финальный)** | **0.668** | 0.743 | **0.940** | **0.771** | 26.7 | 133.6 |
| hybrid + reranker (DiTy) | 0.574 | 0.743 | 0.799 | 0.697 | 1290.6 | 2033.3 |
| hybrid без query understanding | 0.500 | 0.618 | 0.757 | 0.600 | 11.6 | 17.2 |
| hybrid, e5-base | 0.650 | 0.754 | 0.903 | 0.762 | 34.0 | 179.0 |

Источники: `reports/retrieval_eval_dense.json`, `retrieval_eval_hybrid.json`,
`retrieval_eval_rerank.json`, `retrieval_eval_noqu.json`,
`retrieval_eval_e5base_hybrid.json`.

### Итоговый конфиг

- `EMBEDDING_MODEL=intfloat/multilingual-e5-small` (выбор R-0, `docs/embeddings_choice.md`)
- `RETRIEVAL_MODE=hybrid` (BM25 + RRF, `w_dense=1.0`, `w_bm25=1.0`, `rrf_k=60`)
- `RERANKER_ENABLED=false` — cross-encoder `DiTy/cross-encoder-russian-msmarco`
  ухудшил Recall@5 на 9.4 п.п. и nDCG@10 на 7.4 п.п. и поднял p50 до 1.29 с;
  не включаем (по R-5 допускается RRF без реранкера).
- Query understanding включён: сленг/синонимы, негации, травмы, цели, уровень,
  intent `exercise|knowledge|all`, русские словоформы.
- Мягкие приоритеты ранжирования (после RRF): целевая мышца — основная;
  `prefer_ids` (упомянутое упражнение и его `substitutes`); `family_ids` (тот же
  паттерн/основная мышца); «каноничность» (число алиасов + `beginner`).
  Это не меняет семантику жёстких фильтров R-4.
- `CHUNK_MAX_TOKENS=600`, `CHUNK_OVERLAP=0.15`. Sweep 300/600/900 на `data-v1.0`
  дал одинаковые 238 чанков: H2-секции KB короче 300 токенов, параметр влияет
  только на длинные секции.
- e5-base проверен на полном индексе: хуже по Recall@5/nDCG и медленнее, поэтому
  остаёмся на e5-small.

## Итоговые метрики hybrid (по категориям)

| Категория | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| equipment | 0.583 | 0.950 | 0.757 |
| exercise_by_muscle | 0.484 | 0.900 | 0.624 |
| goal | 0.792 | 1.000 | 0.879 |
| nutrition | 0.833 | 1.000 | 0.922 |
| safety | 0.650 | 0.858 | 0.688 |
| slang | 0.765 | 0.950 | 0.838 |

## По kind

| Kind | Запросов | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| exercise | 40 | 0.572 | 0.869 | 0.679 |
| knowledge | 34 | 0.725 | 0.814 | 0.751 |

## Достижение порогов R-8

| Метрика | Порог | Факт | Статус |
|---|---|---|---|
| Recall@5 | ≥ 0.80 | 0.668 | **не достигнут** |
| MRR@10 | ≥ 0.65 | 0.940 | достигнут |
| nDCG@10 | ≥ 0.65 | 0.771 | достигнут |

### Причина невыполнения Recall@5 (error analysis)

1. **Потолок метрики на golden set.** У 17 из 65 запросов в разметке больше 5
   релевантных объектов, поэтому даже идеальный топ-5 не может забрать их все.
   Средний теоретический максимум Recall@5 при текущей разметке — **0.950**
   (например, q001: 6 релевантных → максимум 5/6 = 0.83).
2. **Неполнота разметки `exercise_by_muscle`.** В 15 запросах категории
   `exercise_by_muscle` все 35 нерелевантных результатов в топ-5 — это упражнения,
   у которых целевая мышца есть в `primary_muscles`/`secondary_muscles` (то есть
   формально отвечают на запрос), но они не включены в `relevant`:
   например, q001 «упражнения на грудь»: `cable_chest_press`,
   `incline_barbell_bench_press`, `decline_push_up` — валидные упражнения на грудь,
   отсутствующие в разметке; q004 «упражнения на трицепс»: `triceps_dips`,
   `overhead_rope_extension` и др.
   Правила D-6 требуют не включать «всё остальное», но для запросов вида
   «упражнения на <мышцу>» прямо релевантны все упражнения с этой основной мышцей.
3. **Смешанные safety-запросы.** q044/q036/q039/q045 требуют и KB-документ, и
   упражнения-замены; при 5 слотах часть валидных `grade 1` объектов остаётся за
   пределами топ-5 (Recall@5 0.2–0.4, при этом MRR@10 = 1.0 у части из них).
4. **Порог 0.80 при текущем golden set недостижим без правки разметки/метрики.**
   Это handoff к DATA (см. `reports/rag_handoff.md`): нужно либо размечать все
   валидные упражнения по мышце (grade 1 хотя бы), либо считать Recall@k при
   `k ≥ max|relevant|`, либо ограничить пул «каноническими» упражнениями в самом
   golden set. Подгонять разметку под выдачу запрещено протоколом.

## Топ ошибок (Recall@5 < 1, 45 запросов)

| id | Категория | Запрос | R@5 | MRR@10 | Комментарий |
|---|---|---|---|---|---|
| q044 | safety | отжимания — болят запястья, чем заменить | 0.20 | 0.25 | найдены валидные замены на грудь, но golden ждёт конкретный список + `pain_red_flags` |
| q004 | exercise_by_muscle | упражнения на трицепс | 0.20 | 1.00 | топ-5 — валидные упражнения на трицепс, не размеченные в golden |
| q026 | slang | румынка техника | 0.33 | 1.00 | румынская тяга №1; `stiff_leg_deadlift` и KB `lower_back_safety` за топ-5 |
| q018 | equipment | упражнения на ноги без тренажёров | 0.17 | 1.00 | все результаты без тренажёров; golden содержит 6 упражнений, часть не в топ-5 |
| q045 | safety | можно ли качать пресс при боли в пояснице | 0.40 | 1.00 | KB `lower_back_safety` №1; упражнения-замены не вошли в топ-5 |
| q036 | safety | замена приседу при боли в колене | 0.40 | 1.00 | `knee_safety` и замены найдены, но 5 слотов мало для 5 релевантных |
| q003 | exercise_by_muscle | лучшие упражнения на бицепс | 0.40 | 1.00 | топ-5 — базовые сгибания, часть не размечена |
| q008 | exercise_by_muscle | упражнения на плечи и дельты | 0.33 | 0.50 | много вариантов задней дельты, golden ждёт 6 конкретных |
| q010 | exercise_by_muscle | упражнения на косые мышцы живота | 0.40 | 1.00 | `oblique_crunch` и др. валидны, но не в разметке |

Полный список — `failures` в `reports/retrieval_eval_hybrid.json`.

## Выводы и ограничения

- Query understanding даёт +16.8 п.п. Recall@5 и +17.1 п.п. nDCG@10 относительно
  hybrid без QU — основной вклад в качество.
- Гибридный поиск улучшает MRR (0.940 против 0.918 у dense) и nDCG (0.771 против
  0.766), dense немного лучше по Recall@5 (0.679) и латентности.
- Реранкер на CPU слишком медленный и ухудшает качество на этом golden set —
  оставлен выключенным.
- Латентность гибрида p50 ~27 мс, p95 ~134 мс (без загрузки модели/индекса);
  cold start — загрузка e5-small ~5–10 с + чтение индекса.
- Recall@5 ниже целевого порога по причинам разметки golden set (см. выше);
  MRR@10 и nDCG@10 пороги выполнены. Для выхода на 0.80 нужен handoff к DATA.

## Handoff / версия

- Тег `retrieval-v1.0` **не выставлен**: gate G2 требует Recall@5 ≥ 0.80, но на golden set v1.0 получено 0.668 (причины — неполнота разметки, см. выше). Артефакты готовы; нужен handoff к DATA и повторная оценка после правки golden set / согласования метрики.
- Артефакты: `src/gym_ai/retrieval/`, `scripts/build_index.py`,
  `scripts/eval_retrieval.py`, `scripts/bench_embeddings.py`,
  `docs/embeddings_choice.md`, `reports/retrieval_eval*.json`.
- Контракт `SearchFilters` расширен обратно совместимо опциональными полями
  `prefer_ids`, `family_ids`, `exclude_ids` (см. `reports/rag_handoff.md`).
