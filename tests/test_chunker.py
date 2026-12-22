import json
from pathlib import Path

from gym_ai.retrieval.chunker import (
    chunk_exercises,
    chunk_kb_dir,
    estimate_tokens,
    exercise_card_text,
    exercise_document,
    parse_front_matter,
    split_kb_document,
)

ROOT = Path(__file__).resolve().parents[1]


def test_parse_front_matter_lists():
    text = """---
id: sample
title: Заголовок
category: training
goals: [cut, bulk]
levels: [beginner]
tags: [a, b]
sources: ["https://example.org"]
---

# H1

Body
"""
    fm, body = parse_front_matter(text)
    assert fm["id"] == "sample"
    assert fm["goals"] == ["cut", "bulk"]
    assert fm["levels"] == ["beginner"]
    assert "Body" in body


def test_split_kb_document_sections_and_metadata():
    text = """---
id: test_doc
title: Тестовый документ
category: training
goals: [cut]
levels: [beginner]
tags: [test]
---

# Тестовый документ

Вводный абзац про тренировки.

## Первая секция

Текст первой секции.

## Вторая секция

Текст второй секции.
"""
    chunks = split_kb_document(text, source_rel="kb/training/test_doc.md")
    assert len(chunks) >= 2
    for chunk in chunks:
        assert chunk["id"] == "test_doc"
        assert chunk["kind"] == "knowledge"
        assert chunk["text"].startswith("Тестовый документ · ")
        md = chunk["metadata"]
        assert md["doc_id"] == "test_doc"
        assert md["category"] == "training"
        assert md["goals"] == ["cut"]
        assert md["levels"] == ["beginner"]
        assert md["tags"] == ["test"]
        assert chunk["source"].startswith("kb/training/test_doc.md#")
    assert any("Первая секция" in c["text"] for c in chunks)
    assert any("Вторая секция" in c["text"] for c in chunks)


def test_long_section_is_split_with_overlap():
    paragraph = " ".join(["слово"] * 60)
    body = "\n\n".join([paragraph] * 6)
    text = f"---\nid: long\ntitle: Длинный\ncategory: training\ngoals: [cut]\nlevels: [beginner]\ntags: [x]\n---\n\n## Большая секция\n\n{body}\n"
    chunks = split_kb_document(text, source_rel="kb/training/long.md", max_tokens=120, overlap=0.15)
    assert len(chunks) > 1
    ids = [c["metadata"]["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    for chunk in chunks:
        assert estimate_tokens(chunk["text"]) <= 120 * 2
        assert "Длинный · Большая секция" in chunk["text"]


def test_seed_kb_chunks():
    chunks = chunk_kb_dir(ROOT / "data" / "seed" / "kb")
    doc_ids = {c["metadata"]["doc_id"] for c in chunks}
    assert doc_ids == {
        "seed_full_body_split",
        "seed_progression",
        "seed_exercise_substitution",
        "seed_calorie_deficit",
        "seed_sleep",
    }
    assert len(chunks) >= len(doc_ids)
    for c in chunks:
        assert c["kind"] == "knowledge"
        assert c["metadata"]["chunk_id"].startswith(c["id"])


def test_exercise_card_template():
    exercises = json.loads((ROOT / "data" / "seed" / "exercises.json").read_text(encoding="utf-8"))
    ex = exercises[0]
    text = exercise_card_text(ex)
    assert text.startswith("Упражнение: ")
    assert "Мышцы:" in text
    assert "Оборудование:" in text
    assert "Паттерн:" in text
    assert "Сложность:" in text
    assert "Техника:" in text
    assert "Ошибки:" in text
    assert "Противопоказания/нагрузка:" in text
    doc = exercise_document(ex)
    assert doc["id"] == ex["id"]
    assert doc["kind"] == "exercise"
    assert doc["metadata"]["exercise_id"] == ex["id"]
    assert doc["metadata"]["load_tags"] == ex["contraindications"]
    assert doc["source"] == f"exercises.json#{ex['id']}"


def test_chunk_exercises_seed_count():
    docs = chunk_exercises(ROOT / "data" / "seed" / "exercises.json")
    assert len(docs) == 20
    assert len({d["id"] for d in docs}) == 20
