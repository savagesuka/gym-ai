# R-0 · Выбор модели эмбеддингов

Бенчмарк на seed-наборе (`data/seed/`): 55 документов (20 карточек упражнений +
35 KB-чанков из 5 документов), 12 запросов (10 из `data/seed/toy_queries.json` +
2 дополнительных). Метод: чистый dense-поиск (косинус на нормализованных
векторах), Recall@3 по разметке toy/golden-формата, кодирование 100 текстов
батчами по 32 на CPU.

Воспроизвести:

```bash
python scripts/bench_embeddings.py
```

Сырые результаты: `reports/embeddings_bench.json`.

## Результаты

| Модель | Recall@3 | Размерность | 100 текстов, с (CPU) | Размер на диске, МБ |
|---|---|---|---|---|
| `intfloat/multilingual-e5-small` | **0.668** | 384 | 2.44 | 584 |
| `intfloat/multilingual-e5-base` | 0.610 | 768 | 6.60 | 1082 |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 0.607 | 384 | 0.87 | 458 |

`BAAI/bge-m3` опционально (`--extra-bge-m3`) не запускался: ~2+ ГБ весов и
существенно больший расход памяти на CPU-демо; по опыту e5-small/base уже
покрывают мультиязычные запросы.

## Решение

Выбрана **`intfloat/multilingual-e5-small`**:

- лучший Recall@3 на seed (0.668 против 0.610 у base и 0.607 у MiniLM);
- e5-small **не хуже** e5-base (даже лучше на 5.8 п.п.), значит по правилу R-0
  «если e5-small не хуже e5-base более чем на 5 п.п. — берём small» выбор однозначен;
- в 2.7 раза быстрее кодирует и в 1.85 раза меньше на диске — важно для CPU-демо и
  cold start;
- для e5 обязательно используются префиксы `query: ` / `passage: ` (реализовано
  в `Embedder`, `src/gym_ai/retrieval/embedder.py`).

Параметры по умолчанию:

- `EMBEDDING_MODEL=intfloat/multilingual-e5-small`
- `device=cpu`, `batch_size=32`, L2-нормализация, кэш эмбеддингов в
  `artifacts/cache/embeddings/` (в git не коммитится).

## Замечания

- Размер модели измерен как размер репозитория в кэше HuggingFace (`scan_cache_dir`).
- Кэш моделей HuggingFace настраивается `HF_HOME`; для офлайна после первого
  скачивания можно выставить `HF_HUB_OFFLINE=1`.
- На полном индексе `data-v1.0` (399 векторов) e5-small строит индекс ~25 с на CPU.
