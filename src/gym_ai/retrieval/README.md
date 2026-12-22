# RAG / retrieval-модуль

Роль RAG: эмбеддинги, чанкинг, FAISS-индекс, dense/гибридный поиск, понимание
запроса, сервисный фасад `find_exercises / find_knowledge / substitute_exercise`.

## Быстрый старт

```bash
pip install -r requirements.txt          # Python 3.11+
python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index
python scripts/eval_retrieval.py --index artifacts/index --queries data/eval/retrieval_queries.json --mode hybrid
pytest -q -m "not slow"
```

Первый запуск скачивает `intfloat/multilingual-e5-small` (~470 МБ) в кэш HuggingFace.
Индекс и кэш эмбеддингов в git не коммитятся (`artifacts/` в `.gitignore`).

## Структура

| Файл | Назначение |
|---|---|
| `embedder.py` | `Embedder`: lazy-загрузка модели, префиксы `query:/`passage:` для e5, L2-нормализация, кэш по хэшу текста в `artifacts/cache/embeddings/` |
| `chunker.py` | KB: split по H2, чанки >600 токенов по абзацам с overlap 15%; карточки упражнений по шаблону R-1; метаданные для фильтров |
| `indexer.py` | FAISS `IndexFlatIP`, `meta.jsonl`, `manifest.json`; идемпотентность по `source_hash`, `--force` |
| `retriever.py` | `Retriever`: dense / hybrid (BM25+RRF) / hybrid_rerank, пост-фильтры R-4, дедупликация, fallback |
| `query_understanding.py` | нормализация, сленг из `data/synonyms_ru.json`, негации, травмы, цели, уровень, intent (exercise/knowledge/all), русские словоформы |
| `retrieval_service.py` | фасад для AGENT: `find_exercises`, `find_knowledge`, `substitute_exercise` (+ `find_all`) |
| `metrics.py` | Recall@k, MRR@10, nDCG@10, p50/p95 |
| `config.py` | `RetrievalConfig`, переопределение через env |
| `models.py` | `RetrievedDoc`, `SearchFilters` (совместимы с контрактом K-2) |

## Команды

```bash
# Пересборка индекса (после изменения data/)
python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index --force

# Оценка retrieval (JSON + markdown)
python scripts/eval_retrieval.py --index artifacts/index \
  --queries data/eval/retrieval_queries.json --mode dense \
  --json-out reports/retrieval_eval_dense.json

# Бенчмарк моделей эмбеддингов на seed (R-0)
python scripts/bench_embeddings.py

# Тяжёлый тест реального эмбеддера (медленно)
pytest -q -m slow
```

## Сервисный фасад (R-7)

```python
from gym_ai.retrieval.retrieval_service import RetrievalService

svc = RetrievalService(index_dir="artifacts/index")
svc.find_exercises("упражнение на грудь без штанги", k=5)
svc.find_knowledge("сколько белка при похудении", k=3)
svc.substitute_exercise("barbell_back_squat", "knee_pain", k=3)
```

- `find_exercises` — только упражнения; `find_knowledge` — только KB-чанки
  (дедупликация до документа); `substitute_exercise` — замены по `reason` и
  `constraints` с `metadata.why` на русском.
- Явные `SearchFilters` имеют приоритет над извлечёнными из текста; жёсткие
  исключения (`exclude_equipment`, `exclude_load_tags`, `exclude_muscles`)
  объединяются.
- Если фильтры с `include_*` дают пустой результат, `search_with_fallback`
  повторяет поиск без include-фильтров, сохраняя exclude.

## Семантика фильтров (R-4)

- `include_equipment`: оборудование упражнения ⊆ разрешённому + `bodyweight`;
  `bench` считается вспомогательным и допускается, если разрешено что-то кроме
  `bodyweight` (например, «с гантелями»). `home_basic` разворачивается в
  `{bodyweight, dumbbell, bands, kettlebell, pullup_bar, bench}`.
- `exclude_equipment`: жёсткое исключение при любом пересечении.
- `exclude_load_tags`: пересечение с `contraindications` пусто.
- `include_muscles`: пересечение с `primary ∪ secondary`; приоритет в ранжировании
  отдаётся упражнениям, где мышца основная.
- `exclude_muscles`: нет пересечения с `primary`.
- `difficulty_max`: `beginner < intermediate < advanced`.
- KB: `category`, `goals`, `levels` по front-matter.
- `home_context=True` без `include_equipment` → только домашний инвентарь.
- `min_score` применяется к dense-косинусу (в hybrid RRF-скоры малы, порог 0 по умолчанию).
- Дедупликация: `(kind, id)`, для KB `id = doc_id` (остаётся лучший чанк).

## Конфигурация (env)

`EMBEDDING_MODEL` (по умолчанию `intfloat/multilingual-e5-small`),
`RETRIEVAL_MODE` (`dense|hybrid|hybrid_rerank`, по умолчанию `hybrid`),
`RETRIEVAL_K`, `RETRIEVAL_OVERFETCH`, `RRF_K`, `W_DENSE`, `W_BM25`,
`RETRIEVAL_MIN_SCORE`, `RERANKER_ENABLED`, `RERANKER_MODEL`,
`CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP`, `HF_HUB_OFFLINE`. См. `.env.example`.

## Ограничения

- Модель и индекс грузятся один раз при создании `Retriever` (дружелюбно к
  `st.cache_resource`); холодный старт ~10–15 с на CPU.
- Если `artifacts/index/` отсутствует, `Retriever` бросает `FileNotFoundError`
  с точной командой сборки.
- Офлайн: один раз скачать модель, затем `HF_HUB_OFFLINE=1` — модель берётся из
  локального кэша HuggingFace.
- Подробности оценки и известные ограничения golden set — в
  `reports/retrieval_eval.md`.
