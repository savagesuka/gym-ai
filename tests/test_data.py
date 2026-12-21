# -*- coding: utf-8 -*-
"""Тесты валидатора данных D-8 (stdlib unittest, без внешних зависимостей).

Запуск из корня проекта:
    python -m unittest tests.test_data -v
    python -m pytest tests/test_data.py -q     # если установлен pytest
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import validate_data as vd  # noqa: E402

DATA = ROOT / "data"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestDataValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.errors, cls.summary = vd.run_validation()
        tax = _load(DATA / "taxonomy.json")
        cls.allowed = {
            section: {item["id"] for item in tax[section]}
            for section in ("muscle_groups", "equipment", "patterns", "difficulty",
                            "load_tags", "goals", "dietary_tags")
        }
        cls.exercises = _load(DATA / "exercises.json")

    # --- положительный сценарий -------------------------------------------
    def test_dataset_is_valid(self):
        self.assertEqual(self.errors, [], "\n".join(self.errors))

    def test_summary_counts(self):
        s = self.summary
        self.assertEqual(s["exercises"]["count"], 161)
        self.assertEqual(s["kb"]["count"], 33)
        self.assertEqual(s["products_meals"]["products"], 50)
        self.assertEqual(s["products_meals"]["meals"], 30)
        self.assertEqual(s["golden"]["queries"], 65)
        self.assertEqual(s["fixtures"]["profiles"], 10)
        self.assertEqual(s["fixtures"]["logs"], 9)
        self.assertEqual(s["fixtures"]["states"], 9)
        self.assertEqual(s["seed"]["exercises"], 20)
        self.assertEqual(s["seed"]["kb_docs"], 5)
        self.assertEqual(s["seed"]["meals"], 6)
        self.assertEqual(s["seed"]["toy_queries"], 10)

    # --- негативные сценарии: упражнения ----------------------------------
    def test_exercise_bad_taxonomy_and_self_substitute(self):
        ex = copy.deepcopy(self.exercises[:3])
        ex[0]["primary_muscles"] = ["not_a_muscle"]
        ex[1]["substitutes"] = [ex[1]["id"], "push_up"]
        ex[1]["technique"] = ex[1]["technique"][:2]
        ex[2]["contraindications"] = ["unknown_tag"]
        errors: list[str] = []
        vd.validate_exercises(ex, self.allowed, "test", errors, min_substitutes=1)
        joined = "\n".join(errors)
        self.assertIn("вне таксономии", joined)
        self.assertIn("сам себя", joined)
        self.assertIn("4–7 шагов", joined)
        self.assertIn("contraindications вне load_tags", joined)

    def test_exercise_duplicate_ids_detected(self):
        ex = copy.deepcopy(self.exercises[:3])
        ex[1]["id"] = ex[0]["id"]
        errors: list[str] = []
        vd.validate_exercises(ex, self.allowed, "test", errors, min_substitutes=1)
        self.assertTrue(any("дублирующиеся id" in e for e in errors))

    # --- негативные сценарии: KB -------------------------------------------
    def test_kb_short_body_and_bad_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp) / "kb"
            (kb / "training").mkdir(parents=True)
            short_doc = (
                "---\nid: short_doc\ntitle: Тест\ncategory: training\n"
                "goals: [cut]\nlevels: [beginner]\ntags: [test]\n"
                'sources: ["https://example.com"]\n---\n\n# Тест\n\n'
                "## Что делать\n\n- пункт\n\n## Частые ошибки\n\n- ошибка\n"
            )
            (kb / "training" / "short_doc.md").write_text(short_doc, encoding="utf-8")
            errors: list[str] = []
            vd.validate_kb(kb, self.allowed, "kb", errors)
            joined = "\n".join(errors)
            self.assertIn("слов", joined)
            self.assertIn("H2", joined)
            self.assertNotIn("нет раздела '## Что делать'", joined)

    def test_kb_missing_front_matter_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp) / "kb"
            (kb / "safety").mkdir(parents=True)
            doc = "---\nid: bad_doc\ntitle: Тест\n---\n\n# Тест\n\nтекст\n"
            (kb / "safety" / "bad_doc.md").write_text(doc, encoding="utf-8")
            errors: list[str] = []
            vd.validate_kb(kb, self.allowed, "kb", errors)
            joined = "\n".join(errors)
            for field in ("category", "goals", "levels", "tags", "sources"):
                self.assertIn(f"нет поля '{field}'", joined)
            self.assertIn("category '' не из", joined)
            self.assertIn("нет раздела '## Что делать'", joined)

    def test_kb_safety_requires_doctor_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp) / "kb"
            (kb / "safety").mkdir(parents=True)
            doc = (
                "---\nid: knee_safety\ntitle: Колени\ncategory: safety\n"
                "goals: [cut, maintain, bulk]\nlevels: [beginner]\ntags: [knee]\n"
                'sources: ["https://example.com"]\n---\n\n# Колени\n\n'
                "## Первый раздел\n\nТекст.\n\n## Что делать\n\n- пункт\n\n## Второй раздел\n\nТекст.\n"
            )
            (kb / "safety" / "knee_safety.md").write_text(doc, encoding="utf-8")
            errors: list[str] = []
            vd.validate_kb(kb, self.allowed, "kb", errors)
            joined = "\n".join(errors)
            self.assertIn("Когда остановиться", joined)
            self.assertIn("слов", joined)

    # --- негативные сценарии: блюда ----------------------------------------
    def test_meals_wrong_kcal_and_tags_detected(self):
        products_doc = _load(DATA / "products.json")
        meals_doc = _load(DATA / "meals.json")
        broken = copy.deepcopy(meals_doc)
        broken["meals"][0]["kcal"] += 100
        broken["meals"][1]["tags"] = []
        errors: list[str] = []
        vd.validate_products_and_meals(products_doc, broken, self.allowed, "test", errors, coverage=False)
        joined = "\n".join(errors)
        self.assertIn("не совпадает с пересчётом", joined)
        self.assertIn("не совпадают с авторасчётом", joined)

    # --- негативные сценарии: golden set -----------------------------------
    def test_golden_bad_id_duplicate_and_grade(self):
        doc = {
            "version": "1.0",
            "queries": [
                {"id": "q1", "query": "жим лёжа", "category": "slang",
                 "relevant": [{"kind": "exercise", "id": "nope", "grade": 3}]},
                {"id": "q2", "query": "Жим  лёжа", "category": "slang",
                 "relevant": [{"kind": "exercise", "id": "push_up", "grade": 2}]},
                {"id": "q3", "query": "без релевантных", "category": "slang", "relevant": []},
            ],
        }
        errors: list[str] = []
        vd.validate_golden(doc, {"push_up"}, set(), "test", errors, min_queries=1)
        joined = "\n".join(errors)
        self.assertIn("отсутствует в каталоге", joined)
        self.assertIn("grade", joined)
        self.assertIn("дублирует", joined)
        self.assertIn("нет ни одного объекта с grade 2", joined)
        self.assertIn("нет ни одного релевантного объекта", joined)

    # --- негативные сценарии: фикстуры -------------------------------------
    def test_fixture_log_must_match_plan_targets(self):
        profiles = {p["user_id"]: p for p in (
            _load(f) for f in sorted((DATA / "fixtures" / "profiles").glob("*.json"))
        )}
        ex_by_id = {e["id"]: e for e in self.exercises}
        plans = {p["plan_id"]: p for p in (
            _load(f) for f in sorted((DATA / "fixtures" / "plans").glob("*.json"))
        )}
        log = _load(DATA / "fixtures" / "logs" / "l01_all_top_rpe7.json")
        broken = copy.deepcopy(log)
        broken["entries"][0]["target_sets"] += 1
        errors: list[str] = []
        vd.validate_log(broken, ex_by_id, profiles, "test", errors, plans=plans)
        self.assertTrue(any("не совпадает с планом" in e for e in errors))
        errors_ok: list[str] = []
        vd.validate_log(log, ex_by_id, profiles, "test", errors_ok, plans=plans)
        self.assertEqual(errors_ok, [])

    def test_fixture_profile_gym_equipment_must_be_full(self):
        profile = _load(DATA / "fixtures" / "profiles" / "p01.json")
        broken = copy.deepcopy(profile)
        broken["equipment"] = ["barbell", "dumbbell", "bodyweight"]
        errors: list[str] = []
        vd.validate_profile(broken, self.allowed, "test", errors, expected_user_id="p01")
        self.assertTrue(any("полным списком таксономии" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
