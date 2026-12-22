# gym-ai

Система нейронного поиска (Neural Information Retrieval) и RAG-агент для составления индивидуальных программ тренировок и питания.

Стек: Python, Streamlit, мультиязычные эмбеддинги и векторный индекс, LLM-агент.

## Roadmap

План работ, распределение задач по ролям (DATA, RAG, AGENT, UI), вехи и критерии приёмки — в [ROADMAP.md](ROADMAP.md).

## Структура

```
data/                  данные data-v1.0 (упражнения, KB, golden set, фикстуры)
src/gym_ai/retrieval/  RAG: эмбеддер, чанкер, индекс, retriever, query understanding, фасад
scripts/               build_index.py, eval_retrieval.py, bench_embeddings.py, валидаторы DATA
tests/                 юнит/контрактные тесты (тяжёлые помечены @pytest.mark.slow)
reports/               отчёты (retrieval_eval.md, data_handoff.md)
docs/                  документация (embeddings_choice.md, DATA_CARD.md, kb_guide.md)
```

## RAG (retrieval) — быстрый старт

```bash
pip install -r requirements.txt
python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index
python scripts/eval_retrieval.py --index artifacts/index --queries data/eval/retrieval_queries.json --mode hybrid
pytest -q -m "not slow"
```

Подробности — в [src/gym_ai/retrieval/README.md](src/gym_ai/retrieval/README.md) и [reports/retrieval_eval.md](reports/retrieval_eval.md).
