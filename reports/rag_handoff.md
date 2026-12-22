# RAG handoff · retrieval-v1.0

## Что сдано

- `src/gym_ai/retrieval/` — эмбеддер, чанкер, индексер, retriever (dense/hybrid/rerank),
  query understanding, метрики, сервисный фасад `RetrievalService`.
- `scripts/build_index.py` — сборка/пересборка индекса (идемпотентно, `--force`).
- `scripts/eval_retrieval.py` — оценка на golden set (JSON + markdown).
- `scripts/bench_embeddings.py` — бенчмарк моделей (R-0).
- `docs/embeddings_choice.md`, `reports/retrieval_eval.md`.
- K-1: `requirements.txt`, `.env.example`, `.github/workflows/ci.yml`,
  шаблоны issue/PR, `ruff.toml`, скелет README.
- Тесты: `tests/test_chunker.py`, `test_metrics.py`, `test_query_understanding.py`,
  `test_retriever.py`, `test_retrieval_service.py`, `test_embedder.py` (slow).
  Результат: 90 passed (fast), 1 passed (slow).

## Команды

```bash
pip install -r requirements.txt
python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index --force
python scripts/eval_retrieval.py --index artifacts/index --queries data/eval/retrieval_queries.json --mode hybrid
python scripts/bench_embeddings.py
pytest -q -m "not slow"
```

## Как вызывать фасад (AGENT / UI)

```python
from gym_ai.retrieval.retrieval_service import RetrievalService

svc = RetrievalService(index_dir="artifacts/index")
docs = svc.find_exercises("упражнение на грудь без штанги", k=5)
kb = svc.find_knowledge("сколько белка при похудении", k=3)
subs = svc.substitute_exercise("barbell_back_squat", "knee_pain", k=3)
```

- `find_exercises` / `find_knowledge` возвращают `list[RetrievedDoc]` (контракт K-2).
- `substitute_exercise(exercise_id, reason, constraints=None, k=3)`: `reason` ∈
  `knee_pain | lower_back_pain | shoulder_pain | wrist_pain | equipment | pain`
  (или произвольная строка с ключевыми словами); `metadata.why` — объяснение на русском.
- Если индекс не собран — `FileNotFoundError` с командой сборки (текст в README модуля).
- При отсутствии `src/gym_ai/schemas.py` используются совместимые `RetrievedDoc` /
  `SearchFilters` из `retrieval/models.py`; общий `schemas.py` может заменить их
  без изменения сигнатур (поля совпадают).

## Изменения контракта (обратно совместимые)

В `SearchFilters` добавлены необязательные поля (по умолчанию пустые):
- `prefer_ids: list[str]` — приоритет указанных id (упомянутое упражнение/замены);
- `family_ids: list[str]` — приоритет родственных упражнений;
- `exclude_ids: list[str]` — жёсткое исключение id (замена исходного упражнения).

Старые вызовы с 10 полями K-2 работают без изменений.

## Известные ограничения / handoff к DATA (golden set D-6)

1. **Recall@5 < 0.80 на golden set v1.0** (факт 0.668; MRR@10 0.940 и nDCG@10 0.771
   выше порогов). Причины:
   - у 17/65 запросов >5 релевантных объектов (средний потолок Recall@5 = 0.95);
   - `exercise_by_muscle`: 35/35 нерелевантных результатов в топ-5 — валидные
     упражнения с целевой мышцей, но не включённые в `relevant` (например,
     `cable_chest_press`, `incline_barbell_bench_press`, `decline_push_up` для q001);
   - смешанные safety-запросы (q036/q039/q044/q045) не помещаются в 5 слотов
     «KB + упражнения».
   **Просьба к DATA:** для запросов «упражнения на <мышцу>» размечать все упражнения
   с целевой мышцей (хотя бы grade 1) либо ограничить пул канонических упражнений
   в golden set; для смешанных запросов — увеличить `k` при оценке или раздельную
   разметку по kind. Разметку под выдачу не подгоняли.
2. **Re-ranker** `DiTy/cross-encoder-russian-msmarco` проверен, но выключен:
   ухудшает Recall@5/nDCG и даёт p50 ~1.3 с на CPU.
3. **e5-base** проверен на полном индексе: хуже e5-small по Recall@5/nDCG и медленнее;
   оставлен e5-small (также лучше на seed-бенчмарке R-0).
4. Chunk sweep 300/600/900 не даёт различий на `data-v1.0`: H2-секции KB короче
   300 токенов; параметр работает только для длинных секций.
5. Тег `retrieval-v1.0` не выставлен: G2 требует Recall@5 ≥ 0.80, получено 0.668
   из-за неполноты golden set (см. п. 1). Нужен handoff к DATA: обновить разметку
   D-6 / согласовать метрику, затем повторить eval и выставить тег.
   Удалённых действий (push, PR, issue на GitHub) не выполнялось — по решению
   владельца репозитория.
