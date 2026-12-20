#!/usr/bin/env python3
"""D-8 · Валидатор данных gym-ai (data-v1.0 + seed-набор K-3).

Проверяет только стандартной библиотекой (без внешних зависимостей):
  * таксономию и словарь синонимов (делегирует в validate_taxonomy.py);
  * упражнения (data/exercises.json): уникальные id, обязательные поля,
    мышцы/оборудование/паттерны/теги из таксономии, substitutes существуют
    и не равны самому упражнению, техника 4–7 шагов;
  * KB (data/kb/**): front-matter со всеми полями, уникальные id, тело
    400–1200 слов, цели/уровни/категории из допустимых, ссылки на источники;
  * продукты и блюда (data/products.json, data/meals.json): КБЖУ > 0,
    ссылки на продукты и теги валидны, пересчёт КБЖУ ±10% (4/9/4),
    теги и покрытие по типам приёмов и диетам;
  * golden set (data/eval/retrieval_queries.json): id существуют, ≥1
    релевантный объект, нет дублей запросов, grade ∈ {1, 2}, категории и объём;
  * фикстуры D-7: профили/планы/логи/состояния по схемам K-2, id упражнений
    существуют, оборудование доступно профилю, лог согласован с планом,
    состояния согласованы с планом, у каждого лога есть ожидания в expected.md;
  * seed-набор K-3 (data/seed/): упражнения, KB, продукты, блюда, профили,
    логи, toy_queries.

Запуск: python scripts/validate_data.py
Код возврата 0 — ошибок нет, 1 — есть ошибки.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DATA = ROOT / "data"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import build_meals  # noqa: E402
import validate_taxonomy  # noqa: E402

ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
USER_ID_RE = re.compile(r"^[a-z0-9_]+$")
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+")
H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.M)
H1_RE = re.compile(r"^#\s+\S", re.M)

KB_REQUIRED_FIELDS = ["id", "title", "category", "goals", "levels", "tags", "sources"]
KB_CATEGORIES = ["training", "safety", "recovery", "nutrition"]

EXERCISE_REQUIRED_FIELDS = [
    "id", "name_ru", "name_en", "aliases", "primary_muscles", "secondary_muscles",
    "equipment", "movement_pattern", "difficulty", "technique", "mistakes",
    "contraindications", "substitutes", "media_url", "source", "license",
]

PROFILE_REQUIRED_FIELDS = [
    "user_id", "name", "sex", "age", "height_cm", "weight_kg", "goal", "experience",
    "days_per_week", "training_place", "equipment", "injuries", "medical_notes",
    "dietary", "disliked_products", "sleep_hours", "steps_per_day", "activity_level",
    "updated_at",
]
GYM_EQUIPMENT_EXCLUDED = {"home_basic"}
ACTIVITY_LEVELS = {"sedentary", "light", "moderate", "high"}

PLAN_REQUIRED_FIELDS = [
    "plan_id", "user_id", "variant", "created_at", "goal", "split_name",
    "days_per_week", "days", "summary", "rationale", "citations",
]
PLAN_VARIANTS = {"conservative", "balanced", "intense"}
PLAN_EXERCISE_FIELDS = [
    "exercise_id", "name_ru", "sets", "rep_min", "rep_max", "rest_sec",
    "target_weight_kg", "rir", "note", "technique_short",
]
DAY_REQUIRED_FIELDS = ["day_index", "title", "focus_muscles", "exercises", "estimated_minutes"]

LOG_REQUIRED_FIELDS = [
    "log_id", "user_id", "plan_id", "day_index", "date", "entries", "readiness",
    "duration_min", "note",
]
EXERCISE_LOG_FIELDS = [
    "exercise_id", "target_sets", "target_rep_min", "target_rep_max",
    "target_weight_kg", "sets", "note", "pain", "pain_location", "substituted_from",
]
SET_LOG_FIELDS = ["set_index", "weight_kg", "reps", "rpe", "done"]
READINESS_FIELDS = ["sleep_quality", "soreness", "energy", "stress"]

STATE_REQUIRED_FIELDS = ["plan_id", "user_id", "last_deload_at", "last_log_at", "exercise_states"]
EXERCISE_STATE_FIELDS = ["consecutive_failures", "stagnant_weeks", "last_e1rm", "last_weight_kg"]

GOLDEN_CATEGORIES = ["exercise_by_muscle", "equipment", "slang", "safety", "goal", "nutrition"]
GOLDEN_FULL_MIN = {
    "exercise_by_muscle": 15, "equipment": 10, "slang": 10,
    "safety": 10, "goal": 12, "nutrition": 8,
}
GOLDEN_FULL_TOTAL = 60
SEED_GOLDEN_TOTAL = 10

MEAL_TYPES = ["breakfast", "lunch", "dinner", "snack"]
MAIN_MEAL_TYPES = ["breakfast", "lunch", "dinner"]
REQUIRED_DIETS = ["vegetarian", "lactose_free", "gluten_free", "halal"]


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------
def is_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_str_list(value, non_empty: bool = True) -> bool:
    if not isinstance(value, list):
        return False
    if non_empty and not value:
        return False
    return all(is_str(item) for item in value)


def is_date(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def is_datetime(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def norm_query(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower().replace("ё", "е"))


def load_json(path: Path, errors: list[str]):
    if not path.exists():
        errors.append(f"{path.relative_to(ROOT).as_posix()}: файл не найден")
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        errors.append(f"{path.relative_to(ROOT).as_posix()}: некорректный JSON ({exc})")
        return None


def parse_front_matter(text: str):
    """Возвращает (dict полей или None, тело, список ошибок разбора)."""
    problems: list[str] = []
    if not text.startswith("---"):
        return None, text, ["нет front-matter (файл должен начинаться с ---)"]
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, text, ["front-matter не закрыт строкой ---"]
    raw, body = parts[1], parts[2]
    fields: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            problems.append(f"строка front-matter без ':' ({line[:40]!r})")
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if key in fields:
            problems.append(f"поле front-matter '{key}' повторяется")
        fields[key] = value.strip()
    return fields, body, problems


def parse_inline_list(value: str) -> list[str]:
    v = value.strip()
    if not (v.startswith("[") and v.endswith("]")):
        return [v] if v else []
    inner = v[1:-1].strip()
    if not inner:
        return []
    items: list[str] = []
    cur = ""
    quote = None
    for ch in inner:
        if quote:
            if ch == quote:
                quote = None
            else:
                cur += ch
        elif ch in "\"'":
            quote = ch
        elif ch == ",":
            items.append(cur.strip())
            cur = ""
        else:
            cur += ch
    items.append(cur.strip())
    return [item for item in items if item != ""]


# ---------------------------------------------------------------------------
# Таксономия
# ---------------------------------------------------------------------------
def validate_taxonomy_section(errors: list[str]) -> tuple[dict, dict]:
    tax_errors, tax_stats = validate_taxonomy.validate()
    for err in tax_errors:
        errors.append(f"[taxonomy] {err}")
    taxonomy = load_json(DATA / "taxonomy.json", errors) or {}
    allowed: dict[str, set[str]] = {}
    for section in ("muscle_groups", "equipment", "patterns", "difficulty",
                    "load_tags", "goals", "dietary_tags"):
        items = taxonomy.get(section, [])
        allowed[section] = {item["id"] for item in items if isinstance(item, dict) and "id" in item}
    return allowed, tax_stats


# ---------------------------------------------------------------------------
# Упражнения
# ---------------------------------------------------------------------------
def validate_exercises(exercises, tax: dict, where: str, errors: list[str],
                       min_substitutes: int = 2) -> tuple[set[str], dict]:
    stats: dict = {"count": 0}
    if not isinstance(exercises, list):
        errors.append(f"{where}: ожидался JSON-массив упражнений")
        return set(), stats
    ids: list[str] = []
    for idx, ex in enumerate(exercises):
        if not isinstance(ex, dict):
            errors.append(f"{where}[{idx}]: элемент не объект")
            continue
        ex_id = ex.get("id")
        label = f"{where}/{ex_id if isinstance(ex_id, str) else '#' + str(idx)}"
        for field in EXERCISE_REQUIRED_FIELDS:
            if field not in ex:
                errors.append(f"{label}: нет обязательного поля '{field}'")
        if not isinstance(ex_id, str) or not ID_RE.match(ex_id):
            errors.append(f"{label}: некорректный id {ex_id!r} (ожидается snake_case)")
        else:
            ids.append(ex_id)
        for field in ("name_ru", "name_en", "source", "license"):
            if not is_str(ex.get(field)):
                errors.append(f"{label}: поле '{field}' должно быть непустой строкой")
        media = ex.get("media_url")
        # У одного упражнения (kettlebell_overhead_extension) в источнике нет изображений —
        # пустая строка допустима; непустой media_url обязан быть http(s)-ссылкой.
        if not isinstance(media, str) or (media and not media.startswith(("http://", "https://"))):
            errors.append(f"{label}: media_url должен быть http(s)-ссылкой или пустой строкой")
        if not is_str_list(ex.get("aliases")):
            errors.append(f"{label}: aliases должен быть непустым списком строк")

        primary = ex.get("primary_muscles")
        if not is_str_list(primary):
            errors.append(f"{label}: primary_muscles должен быть непустым списком")
            primary = []
        else:
            if len(set(primary)) != len(primary):
                errors.append(f"{label}: дубли в primary_muscles")
            bad = [m for m in primary if m not in tax["muscle_groups"]]
            if bad:
                errors.append(f"{label}: primary_muscles вне таксономии: {bad}")
        secondary = ex.get("secondary_muscles")
        if not isinstance(secondary, list) or not all(is_str(m) for m in secondary):
            errors.append(f"{label}: secondary_muscles должен быть списком строк")
        else:
            if len(set(secondary)) != len(secondary):
                errors.append(f"{label}: дубли в secondary_muscles")
            bad = [m for m in secondary if m not in tax["muscle_groups"]]
            if bad:
                errors.append(f"{label}: secondary_muscles вне таксономии: {bad}")
            overlap = sorted(set(primary) & set(secondary))
            if overlap:
                errors.append(f"{label}: мышцы одновременно в primary и secondary: {overlap}")

        equipment = ex.get("equipment")
        if not is_str_list(equipment):
            errors.append(f"{label}: equipment должен быть непустым списком")
        else:
            if len(set(equipment)) != len(equipment):
                errors.append(f"{label}: дубли в equipment")
            bad = [e for e in equipment if e not in tax["equipment"]]
            if bad:
                errors.append(f"{label}: equipment вне таксономии: {bad}")

        if ex.get("movement_pattern") not in tax["patterns"]:
            errors.append(f"{label}: movement_pattern {ex.get('movement_pattern')!r} вне таксономии")
        if ex.get("difficulty") not in tax["difficulty"]:
            errors.append(f"{label}: difficulty {ex.get('difficulty')!r} вне таксономии")

        contra = ex.get("contraindications")
        if not isinstance(contra, list) or not all(is_str(t) for t in contra):
            errors.append(f"{label}: contraindications должен быть списком строк")
        else:
            if len(set(contra)) != len(contra):
                errors.append(f"{label}: дубли в contraindications")
            bad = [t for t in contra if t not in tax["load_tags"]]
            if bad:
                errors.append(f"{label}: contraindications вне load_tags: {bad}")

        technique = ex.get("technique")
        if not is_str_list(technique):
            errors.append(f"{label}: technique должен быть непустым списком строк")
        elif not (4 <= len(technique) <= 7):
            errors.append(f"{label}: technique должен содержать 4–7 шагов (сейчас {len(technique)})")

        mistakes = ex.get("mistakes")
        if not is_str_list(mistakes):
            errors.append(f"{label}: mistakes должен быть непустым списком строк")
        elif len(mistakes) < 3:
            errors.append(f"{label}: mistakes — минимум 3 пункта (сейчас {len(mistakes)})")

        subs = ex.get("substitutes")
        if not is_str_list(subs):
            errors.append(f"{label}: substitutes должен быть непустым списком id")
        else:
            if len(set(subs)) != len(subs):
                errors.append(f"{label}: дубли в substitutes")
            if len(subs) < min_substitutes:
                errors.append(f"{label}: substitutes — минимум {min_substitutes} шт. (сейчас {len(subs)})")

    dup = sorted(k for k, n in Counter(ids).items() if n > 1)
    if dup:
        errors.append(f"{where}: дублирующиеся id упражнений: {dup}")
    id_set = set(ids)
    for ex in exercises:
        if not isinstance(ex, dict):
            continue
        ex_id = ex.get("id")
        subs = ex.get("substitutes")
        if not isinstance(subs, list):
            continue
        for sub in subs:
            if not isinstance(sub, str):
                errors.append(f"{where}/{ex_id}: substitute не строка: {sub!r}")
            elif sub == ex_id:
                errors.append(f"{where}/{ex_id}: substitutes содержит сам себя")
            elif sub not in id_set:
                errors.append(f"{where}/{ex_id}: substitute '{sub}' отсутствует в каталоге")
    stats = {
        "count": len(exercises),
        "unique_ids": len(id_set),
        "no_media": sum(1 for e in exercises if isinstance(e, dict) and e.get("media_url") == ""),
    }
    return id_set, stats


# ---------------------------------------------------------------------------
# База знаний
# ---------------------------------------------------------------------------
def validate_kb(kb_dir: Path, tax: dict, where: str, errors: list[str],
                min_words: int = 400, max_words: int = 1200) -> tuple[set[str], dict]:
    ids: list[str] = []
    words_list: list[int] = []
    by_category: Counter = Counter()
    docs = [p for p in sorted(kb_dir.rglob("*.md")) if p.name.lower() != "readme.md"] if kb_dir.exists() else []
    if not docs:
        errors.append(f"{where}: документы KB не найдены ({kb_dir})")
        return set(), {"count": 0}
    for path in docs:
        rel = f"{where}/{path.relative_to(kb_dir).as_posix()}"
        text = path.read_text(encoding="utf-8")
        fields, body, problems = parse_front_matter(text)
        for problem in problems:
            errors.append(f"{rel}: {problem}")
        if fields is None:
            continue
        for field in KB_REQUIRED_FIELDS:
            if field not in fields or not fields[field].strip():
                errors.append(f"{rel}: во front-matter нет поля '{field}'")
        doc_id = fields.get("id", "").strip()
        if not ID_RE.match(doc_id):
            errors.append(f"{rel}: некорректный id {doc_id!r}")
        else:
            ids.append(doc_id)
            if doc_id != path.stem:
                errors.append(f"{rel}: id '{doc_id}' не совпадает с именем файла '{path.stem}'")
        if not fields.get("title", "").strip():
            errors.append(f"{rel}: пустой title")
        category = fields.get("category", "").strip()
        if category not in KB_CATEGORIES:
            errors.append(f"{rel}: category {category!r} не из {KB_CATEGORIES}")
        else:
            by_category[category] += 1
            if path.parent.name != category:
                errors.append(f"{rel}: category '{category}' не совпадает с папкой '{path.parent.name}'")
        goals = parse_inline_list(fields.get("goals", ""))
        if not goals:
            errors.append(f"{rel}: пустой список goals")
        else:
            bad = [g for g in goals if g not in tax["goals"]]
            if bad:
                errors.append(f"{rel}: goals вне таксономии: {bad}")
        levels = parse_inline_list(fields.get("levels", ""))
        if not levels:
            errors.append(f"{rel}: пустой список levels")
        else:
            bad = [lvl for lvl in levels if lvl not in tax["difficulty"]]
            if bad:
                errors.append(f"{rel}: levels вне difficulty: {bad}")
        tags = parse_inline_list(fields.get("tags", ""))
        if not tags:
            errors.append(f"{rel}: пустой список tags")
        sources = parse_inline_list(fields.get("sources", ""))
        if not sources:
            errors.append(f"{rel}: пустой список sources")
        else:
            for src in sources:
                if not src.startswith(("http://", "https://")):
                    errors.append(f"{rel}: источник не является http(s)-ссылкой: {src!r}")

        words = len(WORD_RE.findall(body))
        words_list.append(words)
        if not (min_words <= words <= max_words):
            errors.append(f"{rel}: тело {words} слов, требуется {min_words}–{max_words}")
        if not H1_RE.search(body):
            errors.append(f"{rel}: в теле нет заголовка H1")
        headings = H2_RE.findall(body)
        if len(headings) < 3:
            errors.append(f"{rel}: слишком мало разделов H2 ({len(headings)} < 3)")
        if not any(h.strip() == "Что делать" for h in headings):
            errors.append(f"{rel}: нет раздела '## Что делать'")
        if category == "safety" and not any("Когда остановиться" in h for h in headings):
            errors.append(f"{rel}: в safety-документе нет раздела 'Когда остановиться и обратиться к врачу'")

    dup = sorted(k for k, n in Counter(ids).items() if n > 1)
    if dup:
        errors.append(f"{where}: дублирующиеся id документов: {dup}")
    stats = {
        "count": len(docs),
        "by_category": dict(sorted(by_category.items())),
        "words_min": min(words_list) if words_list else 0,
        "words_max": max(words_list) if words_list else 0,
        "words_avg": round(sum(words_list) / len(words_list), 1) if words_list else 0,
    }
    return set(ids), stats


# ---------------------------------------------------------------------------
# Продукты и блюда
# ---------------------------------------------------------------------------
def validate_products_and_meals(products_doc, meals_doc, tax: dict, where: str,
                                errors: list[str], coverage: bool) -> tuple[dict, dict]:
    pstats: dict = {"products": 0, "meals": 0}
    allowed_tags = tax["dietary_tags"]
    if not isinstance(products_doc, dict):
        errors.append(f"{where}/products: ожидался объект с заголовком и списком products")
        return pstats, {}
    for field in ("version", "basis", "source"):
        if not is_str(products_doc.get(field)):
            errors.append(f"{where}/products: в заголовке нет непустого поля '{field}'")
    products = products_doc.get("products")
    if not isinstance(products, list) or not products:
        errors.append(f"{where}/products: нет непустого списка products")
        return pstats, {}
    products_map: dict[str, dict] = {}
    for idx, product in enumerate(products):
        if not isinstance(product, dict):
            errors.append(f"{where}/products[{idx}]: элемент не объект")
            continue
        pid = product.get("id")
        label = f"{where}/products/{pid if isinstance(pid, str) else '#' + str(idx)}"
        if not isinstance(pid, str) or not ID_RE.match(pid):
            errors.append(f"{label}: некорректный id {pid!r}")
            continue
        if pid in products_map:
            errors.append(f"{label}: дублирующийся id продукта")
        products_map[pid] = product
        if not is_str(product.get("name_ru")):
            errors.append(f"{label}: нет name_ru")
        if not is_str(product.get("category")):
            errors.append(f"{label}: нет category")
        for field in ("kcal", "protein_g", "fat_g", "carbs_g"):
            val = product.get(field)
            if not is_num(val):
                errors.append(f"{label}: поле {field} должно быть числом")
            elif field == "kcal" and val <= 0:
                errors.append(f"{label}: kcal должна быть > 0")
            elif field != "kcal" and val < 0:
                errors.append(f"{label}: {field} не может быть отрицательным")
        if is_num(product.get("kcal")) and product["kcal"] > 0:
            if not any(is_num(product.get(f)) and product[f] > 0 for f in ("protein_g", "fat_g", "carbs_g")):
                errors.append(f"{label}: все макронутриенты нулевые при kcal > 0")
        tags = product.get("tags")
        if not isinstance(tags, list) or not all(is_str(t) for t in tags):
            errors.append(f"{label}: tags должен быть списком строк")
        else:
            if len(set(tags)) != len(tags):
                errors.append(f"{label}: дубли в tags")
            bad = [t for t in tags if t not in allowed_tags]
            if bad:
                errors.append(f"{label}: теги вне taxonomy.dietary_tags: {bad}")

    if not isinstance(meals_doc, dict):
        errors.append(f"{where}/meals: ожидался объект с заголовком и списком meals")
        return {"products": len(products_map)}, {}
    for field in ("version", "note"):
        if not is_str(meals_doc.get(field)):
            errors.append(f"{where}/meals: в заголовке нет непустого поля '{field}'")
    meals = meals_doc.get("meals")
    if not isinstance(meals, list) or not meals:
        errors.append(f"{where}/meals: нет непустого списка meals")
        return {"products": len(products_map)}, {}
    meal_ids: list[str] = []
    type_counts: Counter = Counter()
    tag_counts: Counter = Counter()
    diet_main: dict[str, Counter] = {d: Counter() for d in REQUIRED_DIETS}
    for idx, meal in enumerate(meals):
        if not isinstance(meal, dict):
            errors.append(f"{where}/meals[{idx}]: элемент не объект")
            continue
        mid = meal.get("id")
        label = f"{where}/meals/{mid if isinstance(mid, str) else '#' + str(idx)}"
        if not isinstance(mid, str) or not ID_RE.match(mid):
            errors.append(f"{label}: некорректный id {mid!r}")
        else:
            meal_ids.append(mid)
        if not is_str(meal.get("name")):
            errors.append(f"{label}: нет name")
        meal_type = meal.get("meal_type")
        if meal_type not in MEAL_TYPES:
            errors.append(f"{label}: недопустимый meal_type {meal_type!r}")
        else:
            type_counts[meal_type] += 1
        if not isinstance(meal.get("minutes"), (int, float)) or isinstance(meal.get("minutes"), bool) or meal["minutes"] <= 0:
            errors.append(f"{label}: некорректное minutes {meal.get('minutes')!r}")
        if not is_str(meal.get("instructions_short")):
            errors.append(f"{label}: нет instructions_short")
        ingredients = meal.get("ingredients")
        if not isinstance(ingredients, list) or not ingredients:
            errors.append(f"{label}: пустой список ингредиентов")
        else:
            for ing in ingredients:
                if not isinstance(ing, dict):
                    errors.append(f"{label}: ингредиент не объект")
                    continue
                if ing.get("product_id") not in products_map:
                    errors.append(f"{label}: неизвестный product_id {ing.get('product_id')!r}")
                grams = ing.get("grams")
                if not is_num(grams) or grams <= 0:
                    errors.append(f"{label}: некорректные граммы для {ing.get('product_id')!r}: {grams!r}")

        for field in ("kcal", "protein_g", "fat_g", "carbs_g"):
            val = meal.get(field)
            if not is_num(val) or val <= 0:
                errors.append(f"{label}: {field} должно быть > 0 (сейчас {val!r})")

        tags = meal.get("tags")
        if not isinstance(tags, list) or not all(is_str(t) for t in tags):
            errors.append(f"{label}: tags должен быть списком строк")
            tags = []
        else:
            if len(set(tags)) != len(tags):
                errors.append(f"{label}: дубли в tags")
            bad = [t for t in tags if t not in allowed_tags]
            if bad:
                errors.append(f"{label}: теги вне taxonomy.dietary_tags: {bad}")

        # Пересчёт КБЖУ и тегов из ингредиентов (та же логика, что build_meals.py)
        recomputed = build_meals.compute(meal, products_map, errors)
        if is_num(meal.get("kcal")) and meal["kcal"] != recomputed["kcal"]:
            errors.append(
                f"{label}: kcal={meal['kcal']} не совпадает с пересчётом из ингредиентов "
                f"({recomputed['kcal']})"
            )
        for field in ("protein_g", "fat_g", "carbs_g"):
            if is_num(meal.get(field)) and abs(meal[field] - recomputed[field]) > 0.05:
                errors.append(
                    f"{label}: {field}={meal[field]} не совпадает с пересчётом "
                    f"({recomputed[field]})"
                )
        if sorted(tags) != sorted(recomputed["tags"]):
            errors.append(
                f"{label}: tags={sorted(tags)} не совпадают с авторасчётом "
                f"{sorted(recomputed['tags'])} (перезапустите scripts/build_meals.py)"
            )
        for t in tags:
            tag_counts[t] += 1
        if meal_type in MAIN_MEAL_TYPES:
            for diet in REQUIRED_DIETS:
                if diet in tags:
                    diet_main[diet][meal_type] += 1

    dup = sorted(k for k, n in Counter(meal_ids).items() if n > 1)
    if dup:
        errors.append(f"{where}/meals: дублирующиеся id блюд: {dup}")

    if coverage:
        minimums = {"breakfast": 8, "lunch": 8, "dinner": 8, "snack": 5}
        for meal_type, need in minimums.items():
            if type_counts[meal_type] < need:
                errors.append(f"{where}/meals: приёмов '{meal_type}' {type_counts[meal_type]} < {need}")
        if tag_counts["quick_15"] < 10:
            errors.append(f"{where}/meals: блюд quick_15 {tag_counts['quick_15']} < 10")
        if tag_counts["high_protein"] < 10:
            errors.append(f"{where}/meals: блюд high_protein {tag_counts['high_protein']} < 10")
        for diet in REQUIRED_DIETS:
            for meal_type in MAIN_MEAL_TYPES:
                if diet_main[diet][meal_type] < 2:
                    errors.append(
                        f"{where}/meals: для диеты '{diet}' и приёма '{meal_type}' "
                        f"{diet_main[diet][meal_type]} < 2"
                    )
    else:
        for meal_type in MEAL_TYPES:
            if type_counts[meal_type] < 1:
                errors.append(f"{where}/meals: нет ни одного приёма типа '{meal_type}'")

    pstats = {
        "products": len(products_map),
        "meals": len(meals),
        "meal_types": {t: type_counts[t] for t in MEAL_TYPES},
        "tags": {t: tag_counts[t] for t in sorted(tag_counts)},
        "diet_main": {d: {t: diet_main[d][t] for t in MAIN_MEAL_TYPES} for d in REQUIRED_DIETS},
    }
    return pstats, {"products_map": products_map}


# ---------------------------------------------------------------------------
# Golden set / toy queries
# ---------------------------------------------------------------------------
def validate_golden(doc, exercise_ids: set[str], kb_ids: set[str], where: str,
                    errors: list[str], min_queries: int,
                    required_category_min: dict | None = None) -> dict:
    stats: dict = {"queries": 0, "judgments": 0}
    if not isinstance(doc, dict):
        errors.append(f"{where}: ожидался объект с полем queries")
        return stats
    if not is_str(doc.get("version")):
        errors.append(f"{where}: нет version")
    queries = doc.get("queries")
    if not isinstance(queries, list):
        errors.append(f"{where}: нет списка queries")
        return stats
    if len(queries) < min_queries:
        errors.append(f"{where}: запросов {len(queries)} < {min_queries}")
    ids: list[str] = []
    seen_queries: dict[str, str] = {}
    cat_counts: Counter = Counter()
    kind_counts: Counter = Counter()
    judgments = 0
    for idx, q in enumerate(queries):
        if not isinstance(q, dict):
            errors.append(f"{where}[{idx}]: элемент не объект")
            continue
        qid = q.get("id")
        label = f"{where}/{qid if isinstance(qid, str) else '#' + str(idx)}"
        if not is_str(qid):
            errors.append(f"{label}: нет id")
        else:
            ids.append(qid)
        query = q.get("query")
        if not is_str(query):
            errors.append(f"{label}: пустой query")
        else:
            nq = norm_query(query)
            if nq in seen_queries:
                errors.append(f"{label}: запрос дублирует {seen_queries[nq]} ('{query}')")
            else:
                seen_queries[nq] = str(qid)
        category = q.get("category")
        if category not in GOLDEN_CATEGORIES:
            errors.append(f"{label}: недопустимая категория {category!r}")
        else:
            cat_counts[category] += 1
        if "notes" in q and not isinstance(q["notes"], str):
            errors.append(f"{label}: notes должен быть строкой")
        relevant = q.get("relevant")
        if not isinstance(relevant, list) or not relevant:
            errors.append(f"{label}: нет ни одного релевантного объекта")
            continue
        seen_rel: set[tuple[str, str]] = set()
        has_grade2 = False
        for rel in relevant:
            if not isinstance(rel, dict):
                errors.append(f"{label}: элемент relevant не объект")
                continue
            kind = rel.get("kind")
            rid = rel.get("id")
            grade = rel.get("grade")
            if kind not in ("exercise", "knowledge"):
                errors.append(f"{label}: kind {kind!r} не из {{exercise, knowledge}}")
                continue
            if kind == "exercise":
                if not isinstance(rid, str) or rid not in exercise_ids:
                    errors.append(f"{label}: упражнение '{rid}' отсутствует в каталоге")
            else:
                if not isinstance(rid, str) or rid not in kb_ids:
                    errors.append(f"{label}: документ KB '{rid}' отсутствует в data/kb")
            if not is_int(grade) or grade not in (1, 2):
                errors.append(f"{label}: grade {grade!r} не из {{1, 2}} для {kind}:{rid}")
            elif grade == 2:
                has_grade2 = True
            if isinstance(rid, str):
                key = (str(kind), rid)
                if key in seen_rel:
                    errors.append(f"{label}: дубль в relevant {kind}:{rid}")
                seen_rel.add(key)
            kind_counts[str(kind)] += 1
            judgments += 1
        if not has_grade2:
            errors.append(f"{label}: нет ни одного объекта с grade 2 (прямой ответ)")

    dup = sorted(k for k, n in Counter(ids).items() if n > 1)
    if dup:
        errors.append(f"{where}: дублирующиеся id запросов: {dup}")
    if required_category_min:
        for category, need in required_category_min.items():
            if cat_counts[category] < need:
                errors.append(f"{where}: категория '{category}' {cat_counts[category]} < {need}")
    stats = {
        "queries": len(queries),
        "judgments": judgments,
        "categories": {c: cat_counts[c] for c in GOLDEN_CATEGORIES if cat_counts[c]},
        "kinds": dict(sorted(kind_counts.items())),
    }
    return stats


# ---------------------------------------------------------------------------
# Фикстуры D-7: профили, планы, логи, состояния
# ---------------------------------------------------------------------------
def validate_profile(profile, tax: dict, where: str, errors: list[str],
                     expected_user_id: str | None = None) -> None:
    if not isinstance(profile, dict):
        errors.append(f"{where}: профиль не объект")
        return
    for field in PROFILE_REQUIRED_FIELDS:
        if field not in profile:
            errors.append(f"{where}: нет обязательного поля '{field}'")
    uid = profile.get("user_id")
    if not isinstance(uid, str) or not USER_ID_RE.match(uid):
        errors.append(f"{where}: некорректный user_id {uid!r}")
    elif expected_user_id is not None and uid != expected_user_id:
        errors.append(f"{where}: user_id '{uid}' не совпадает с именем файла '{expected_user_id}'")
    if not is_str(profile.get("name")):
        errors.append(f"{where}: нет name")
    if profile.get("sex") not in ("male", "female"):
        errors.append(f"{where}: sex {profile.get('sex')!r} не из {{male, female}}")
    age = profile.get("age")
    if not is_int(age) or not (14 <= age <= 100):
        errors.append(f"{where}: некорректный age {age!r}")
    height = profile.get("height_cm")
    if not is_num(height) or not (120 <= height <= 250):
        errors.append(f"{where}: некорректный height_cm {height!r}")
    weight = profile.get("weight_kg")
    if not is_num(weight) or not (30 <= weight <= 300):
        errors.append(f"{where}: некорректный weight_kg {weight!r}")
    if profile.get("goal") not in tax["goals"]:
        errors.append(f"{where}: goal {profile.get('goal')!r} вне таксономии")
    if profile.get("experience") not in tax["difficulty"]:
        errors.append(f"{where}: experience {profile.get('experience')!r} вне таксономии")
    dpw = profile.get("days_per_week")
    if not is_int(dpw) or not (2 <= dpw <= 6):
        errors.append(f"{where}: days_per_week {dpw!r} не в диапазоне 2–6")
    place = profile.get("training_place")
    if place not in ("gym", "home"):
        errors.append(f"{where}: training_place {place!r} не из {{gym, home}}")
    equipment = profile.get("equipment")
    if not is_str_list(equipment):
        errors.append(f"{where}: equipment должен быть непустым списком")
    else:
        if len(set(equipment)) != len(equipment):
            errors.append(f"{where}: дубли в equipment")
        bad = [e for e in equipment if e not in tax["equipment"]]
        if bad:
            errors.append(f"{where}: equipment вне таксономии: {bad}")
        if place == "gym":
            expected_gym = tax["equipment"] - GYM_EQUIPMENT_EXCLUDED
            if set(equipment) != expected_gym:
                errors.append(
                    f"{where}: для зала equipment должен быть полным списком таксономии "
                    f"без home_basic (не хватает {sorted(expected_gym - set(equipment))}, "
                    f"лишние {sorted(set(equipment) - expected_gym)})"
                )
    for field in ("injuries", "medical_notes", "disliked_products"):
        val = profile.get(field)
        if not isinstance(val, list) or not all(is_str(x) for x in val):
            errors.append(f"{where}: {field} должен быть списком непустых строк")
    dietary = profile.get("dietary")
    if not isinstance(dietary, list) or not all(is_str(x) for x in dietary):
        errors.append(f"{where}: dietary должен быть списком строк")
    else:
        if len(set(dietary)) != len(dietary):
            errors.append(f"{where}: дубли в dietary")
        bad = [d for d in dietary if d not in tax["dietary_tags"]]
        if bad:
            errors.append(f"{where}: dietary вне taxonomy.dietary_tags: {bad}")
    sleep = profile.get("sleep_hours")
    if not is_num(sleep) or not (0 < sleep <= 24):
        errors.append(f"{where}: некорректный sleep_hours {sleep!r}")
    steps = profile.get("steps_per_day")
    if not is_int(steps) or not (0 <= steps <= 100000):
        errors.append(f"{where}: некорректный steps_per_day {steps!r}")
    if profile.get("activity_level") not in ACTIVITY_LEVELS:
        errors.append(f"{where}: activity_level {profile.get('activity_level')!r} вне допустимых")
    if not is_datetime(profile.get("updated_at")):
        errors.append(f"{where}: updated_at не ISO-datetime: {profile.get('updated_at')!r}")


def validate_plan(plan, profiles: dict[str, dict], ex_by_id: dict[str, dict], kb_ids: set[str],
                  tax: dict, where: str, errors: list[str]) -> dict:
    """Возвращает {'exercises': set[str], 'days': {day_index: set[exercise_id]}}."""
    info: dict = {"exercises": set(), "days": {}, "count": 0}
    if not isinstance(plan, dict):
        errors.append(f"{where}: план не объект")
        return info
    for field in PLAN_REQUIRED_FIELDS:
        if field not in plan:
            errors.append(f"{where}: нет обязательного поля '{field}'")
    pid = plan.get("plan_id")
    if not is_str(pid):
        errors.append(f"{where}: нет plan_id")
    elif pid != Path(where).stem:
        errors.append(f"{where}: plan_id '{pid}' не совпадает с именем файла")
    uid = plan.get("user_id")
    profile = profiles.get(uid) if isinstance(uid, str) else None
    if profile is None:
        errors.append(f"{where}: user_id '{uid}' отсутствует среди профилей")
    if plan.get("variant") not in PLAN_VARIANTS:
        errors.append(f"{where}: variant {plan.get('variant')!r} не из {sorted(PLAN_VARIANTS)}")
    if not is_datetime(plan.get("created_at")):
        errors.append(f"{where}: created_at не ISO-datetime: {plan.get('created_at')!r}")
    if plan.get("goal") not in tax["goals"]:
        errors.append(f"{where}: goal {plan.get('goal')!r} вне таксономии")
    elif profile is not None and plan.get("goal") != profile.get("goal"):
        errors.append(f"{where}: goal '{plan.get('goal')}' не совпадает с целью профиля '{profile.get('goal')}'")
    if not is_str(plan.get("split_name")):
        errors.append(f"{where}: нет split_name")
    if not is_str(plan.get("summary")):
        errors.append(f"{where}: нет summary")
    if not is_str(plan.get("rationale")):
        errors.append(f"{where}: нет rationale")
    citations = plan.get("citations")
    if not is_str_list(citations):
        errors.append(f"{where}: citations должен быть непустым списком id KB")
    else:
        if len(set(citations)) != len(citations):
            errors.append(f"{where}: дубли в citations")
        bad = [c for c in citations if c not in kb_ids]
        if bad:
            errors.append(f"{where}: citations ссылаются на несуществующие документы KB: {bad}")

    days = plan.get("days")
    if not isinstance(days, list) or not days:
        errors.append(f"{where}: нет непустого списка days")
        return info
    dpw = plan.get("days_per_week")
    if not is_int(dpw) or not (2 <= dpw <= 6):
        errors.append(f"{where}: days_per_week {dpw!r} не в диапазоне 2–6")
    elif dpw != len(days):
        errors.append(f"{where}: days_per_week={dpw} не равно числу дней {len(days)}")

    # Правила травм применяются к планам, созданным не раньше обновления профиля
    injuries_text = " ".join(profile.get("injuries", [])) if profile else ""
    injuries_text = injuries_text.lower()
    plan_after_update = False
    if profile is not None and is_datetime(plan.get("created_at")) and is_datetime(profile.get("updated_at")):
        plan_after_update = (
            dt.datetime.fromisoformat(plan["created_at"].replace("Z", "+00:00"))
            >= dt.datetime.fromisoformat(profile["updated_at"].replace("Z", "+00:00"))
        )
    profile_equipment = set(profile.get("equipment", [])) if profile else set()

    seen_day_indices: list[int] = []
    for d_idx, day in enumerate(days):
        if not isinstance(day, dict):
            errors.append(f"{where}: день #{d_idx + 1} не объект")
            continue
        day_index = day.get("day_index")
        dlabel = f"{where}/day[{day_index}]"
        for field in DAY_REQUIRED_FIELDS:
            if field not in day:
                errors.append(f"{dlabel}: нет обязательного поля '{field}'")
        if not is_int(day_index) or day_index < 1:
            errors.append(f"{dlabel}: некорректный day_index {day_index!r}")
        else:
            seen_day_indices.append(day_index)
        if not is_str(day.get("title")):
            errors.append(f"{dlabel}: нет title")
        focus = day.get("focus_muscles")
        if not is_str_list(focus):
            errors.append(f"{dlabel}: focus_muscles должен быть непустым списком")
        else:
            bad = [m for m in focus if m not in tax["muscle_groups"]]
            if bad:
                errors.append(f"{dlabel}: focus_muscles вне таксономии: {bad}")
        est = day.get("estimated_minutes")
        if not is_num(est) or not (10 <= est <= 240):
            errors.append(f"{dlabel}: некорректный estimated_minutes {est!r}")
        exercises = day.get("exercises")
        if not isinstance(exercises, list) or not exercises:
            errors.append(f"{dlabel}: нет непустого списка exercises")
            continue
        if not (4 <= len(exercises) <= 8):
            errors.append(f"{dlabel}: упражнений {len(exercises)}, требуется 4–8")
        day_ex_ids: list[str] = []
        for e_idx, ex in enumerate(exercises):
            elabel = f"{dlabel}/exercise[{e_idx}]"
            if not isinstance(ex, dict):
                errors.append(f"{elabel}: элемент не объект")
                continue
            ex_id = ex.get("exercise_id")
            elabel = f"{dlabel}/{ex_id}"
            for field in PLAN_EXERCISE_FIELDS:
                if field not in ex:
                    errors.append(f"{elabel}: нет обязательного поля '{field}'")
            catalog = ex_by_id.get(ex_id) if isinstance(ex_id, str) else None
            if catalog is None:
                errors.append(f"{elabel}: exercise_id '{ex_id}' отсутствует в data/exercises.json")
            else:
                day_ex_ids.append(ex_id)
                info["exercises"].add(ex_id)
                if ex.get("name_ru") != catalog.get("name_ru"):
                    errors.append(f"{elabel}: name_ru не совпадает с каталогом")
                if profile is not None:
                    unavailable = sorted(set(catalog.get("equipment", [])) - profile_equipment)
                    if unavailable:
                        errors.append(f"{elabel}: оборудование {unavailable} недоступно профилю {uid}")
                if plan_after_update and profile is not None:
                    contra = set(catalog.get("contraindications", []))
                    if "колен" in injuries_text and "knee_load" in contra:
                        errors.append(f"{elabel}: knee_load при травме колена в профиле {uid}")
                    if "поясниц" in injuries_text and "lower_back_load" in contra:
                        errors.append(f"{elabel}: lower_back_load при травме поясницы в профиле {uid}")
                    if "плеч" in injuries_text and "shoulder_overhead" in contra:
                        errors.append(f"{elabel}: shoulder_overhead при травме плеча в профиле {uid}")
            sets = ex.get("sets")
            if not is_int(sets) or not (1 <= sets <= 6):
                errors.append(f"{elabel}: некорректный sets {sets!r}")
            rmin, rmax = ex.get("rep_min"), ex.get("rep_max")
            if not is_int(rmin) or rmin < 1:
                errors.append(f"{elabel}: некорректный rep_min {rmin!r}")
            if not is_int(rmax) or rmax < 1:
                errors.append(f"{elabel}: некорректный rep_max {rmax!r}")
            if is_int(rmin) and is_int(rmax) and rmin > rmax:
                errors.append(f"{elabel}: rep_min={rmin} > rep_max={rmax}")
            rest = ex.get("rest_sec")
            if not is_num(rest) or not (15 <= rest <= 600):
                errors.append(f"{elabel}: некорректный rest_sec {rest!r}")
            tw = ex.get("target_weight_kg")
            if tw is not None and (not is_num(tw) or tw <= 0):
                errors.append(f"{elabel}: target_weight_kg должен быть null или > 0 (сейчас {tw!r})")
            if tw is None and not is_str(ex.get("note")):
                errors.append(f"{elabel}: при target_weight_kg=null нужен непустой note (например, 'Собственный вес')")
            rir = ex.get("rir")
            if not is_int(rir) or not (0 <= rir <= 5):
                errors.append(f"{elabel}: некорректный rir {rir!r}")
            if not isinstance(ex.get("note"), str):
                errors.append(f"{elabel}: note должен быть строкой")
            if not is_str(ex.get("technique_short")):
                errors.append(f"{elabel}: нет technique_short")
        if len(set(day_ex_ids)) != len(day_ex_ids):
            errors.append(f"{dlabel}: дублирующиеся exercise_id в дне")
        if is_int(day_index):
            info["days"][day_index] = set(day_ex_ids)

    if len(set(seen_day_indices)) != len(seen_day_indices):
        errors.append(f"{where}: дублирующиеся day_index {seen_day_indices}")
    if sorted(seen_day_indices) != list(range(1, len(days) + 1)):
        errors.append(f"{where}: day_index должны идти подряд с 1 (сейчас {seen_day_indices})")
    info["count"] = len(days)
    return info


def validate_log(log, ex_by_id: dict[str, dict], profiles: dict[str, dict], where: str,
                 errors: list[str], plans: dict[str, dict] | None = None,
                 expected_log_id: str | None = None) -> None:
    if not isinstance(log, dict):
        errors.append(f"{where}: лог не объект")
        return
    for field in LOG_REQUIRED_FIELDS:
        if field not in log:
            errors.append(f"{where}: нет обязательного поля '{field}'")
    lid = log.get("log_id")
    if not is_str(lid):
        errors.append(f"{where}: нет log_id")
    elif expected_log_id is not None and lid != expected_log_id:
        errors.append(f"{where}: log_id '{lid}' не совпадает с именем файла '{expected_log_id}'")
    uid = log.get("user_id")
    if not isinstance(uid, str) or uid not in profiles:
        errors.append(f"{where}: user_id '{uid}' отсутствует среди профилей")
    plan_id = log.get("plan_id")
    if not is_str(plan_id):
        errors.append(f"{where}: нет plan_id")
    day_index = log.get("day_index")
    if not is_int(day_index) or day_index < 1:
        errors.append(f"{where}: некорректный day_index {day_index!r}")
    if not is_date(log.get("date")):
        errors.append(f"{where}: date должна быть YYYY-MM-DD (сейчас {log.get('date')!r})")
    dur = log.get("duration_min")
    if not is_num(dur) or dur <= 0:
        errors.append(f"{where}: некорректный duration_min {dur!r}")
    if not isinstance(log.get("note"), str):
        errors.append(f"{where}: note должен быть строкой")

    readiness = log.get("readiness")
    if not isinstance(readiness, dict):
        errors.append(f"{where}: readiness должен быть объектом")
    else:
        for field in READINESS_FIELDS:
            val = readiness.get(field)
            if not is_int(val) or not (1 <= val <= 5):
                errors.append(f"{where}: readiness.{field}={val!r} должен быть целым 1–5")

    entries = log.get("entries")
    if not isinstance(entries, list) or not entries:
        errors.append(f"{where}: нет непустого списка entries")
        return
    plan_day: dict[str, dict] | None = None
    plan = plans.get(plan_id) if (plans is not None and isinstance(plan_id, str)) else None
    if plans is not None:
        if plan is None:
            errors.append(f"{where}: plan_id '{plan_id}' отсутствует в data/fixtures/plans")
        else:
            if plan.get("user_id") != uid:
                errors.append(f"{where}: user_id '{uid}' не совпадает с user_id плана '{plan.get('user_id')}'")
            day = next((d for d in plan.get("days", []) if d.get("day_index") == day_index), None)
            if day is None:
                errors.append(f"{where}: в плане '{plan_id}' нет дня day_index={day_index}")
            else:
                plan_day = {e["exercise_id"]: e for e in day.get("exercises", []) if isinstance(e, dict)}

    seen_ex: list[str] = []
    for e_idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"{where}: entries[{e_idx}] не объект")
            continue
        ex_id = entry.get("exercise_id")
        elabel = f"{where}/{ex_id if isinstance(ex_id, str) else '#' + str(e_idx)}"
        for field in EXERCISE_LOG_FIELDS:
            if field not in entry:
                errors.append(f"{elabel}: нет обязательного поля '{field}'")
        if not isinstance(ex_id, str) or ex_id not in ex_by_id:
            errors.append(f"{elabel}: exercise_id '{ex_id}' отсутствует в data/exercises.json")
        else:
            seen_ex.append(ex_id)
        tsets = entry.get("target_sets")
        if not is_int(tsets) or not (1 <= tsets <= 6):
            errors.append(f"{elabel}: некорректный target_sets {tsets!r}")
        rmin, rmax = entry.get("target_rep_min"), entry.get("target_rep_max")
        if not is_int(rmin) or rmin < 1:
            errors.append(f"{elabel}: некорректный target_rep_min {rmin!r}")
        if not is_int(rmax) or rmax < 1:
            errors.append(f"{elabel}: некорректный target_rep_max {rmax!r}")
        if is_int(rmin) and is_int(rmax) and rmin > rmax:
            errors.append(f"{elabel}: target_rep_min={rmin} > target_rep_max={rmax}")
        tw = entry.get("target_weight_kg")
        if tw is not None and (not is_num(tw) or tw <= 0):
            errors.append(f"{elabel}: target_weight_kg должен быть null или > 0 (сейчас {tw!r})")
        if plan_day is not None:
            pe = plan_day.get(ex_id)
            if pe is None:
                errors.append(f"{elabel}: упражнения нет в дне {day_index} плана '{plan_id}'")
            else:
                for log_field, plan_field in (
                    ("target_sets", "sets"), ("target_rep_min", "rep_min"),
                    ("target_rep_max", "rep_max"), ("target_weight_kg", "target_weight_kg"),
                ):
                    if entry.get(log_field) != pe.get(plan_field):
                        errors.append(
                            f"{elabel}: {log_field}={entry.get(log_field)!r} не совпадает с планом "
                            f"({plan_field}={pe.get(plan_field)!r})"
                        )
        if not isinstance(entry.get("note"), str):
            errors.append(f"{elabel}: note должен быть строкой")
        pain = entry.get("pain")
        if not isinstance(pain, bool):
            errors.append(f"{elabel}: pain должен быть bool")
        pain_location = entry.get("pain_location")
        if pain is True and not is_str(pain_location):
            errors.append(f"{elabel}: при pain=true нужна непустая pain_location")
        if pain is False and pain_location is not None:
            errors.append(f"{elabel}: при pain=false pain_location должен быть null")
        sub_from = entry.get("substituted_from")
        if sub_from is not None:
            if not isinstance(sub_from, str) or sub_from not in ex_by_id:
                errors.append(f"{elabel}: substituted_from '{sub_from}' отсутствует в каталоге")
            elif sub_from == ex_id:
                errors.append(f"{elabel}: substituted_from совпадает с exercise_id")

        sets = entry.get("sets")
        if not isinstance(sets, list) or not sets:
            errors.append(f"{elabel}: нет непустого списка sets")
            continue
        done_count = 0
        for s_idx, st in enumerate(sets):
            slabel = f"{elabel}/set[{s_idx + 1}]"
            if not isinstance(st, dict):
                errors.append(f"{slabel}: подход не объект")
                continue
            for field in SET_LOG_FIELDS:
                if field not in st:
                    errors.append(f"{slabel}: нет обязательного поля '{field}'")
            if st.get("set_index") != s_idx + 1:
                errors.append(f"{slabel}: set_index={st.get('set_index')!r}, ожидается {s_idx + 1}")
            weight = st.get("weight_kg")
            if not is_num(weight) or weight < 0:
                errors.append(f"{slabel}: некорректный weight_kg {weight!r}")
            elif weight == 0 and tw is not None:
                errors.append(f"{slabel}: weight_kg=0 при целевом весе {tw}")
            reps = st.get("reps")
            if not is_int(reps) or not (1 <= reps <= 100):
                errors.append(f"{slabel}: некорректный reps {reps!r}")
            rpe = st.get("rpe")
            if not is_num(rpe) or not (1 <= rpe <= 10):
                errors.append(f"{slabel}: некорректный rpe {rpe!r} (ожидается 1–10)")
            done = st.get("done")
            if not isinstance(done, bool):
                errors.append(f"{slabel}: done должен быть bool")
            elif done:
                done_count += 1
        if done_count == 0:
            errors.append(f"{elabel}: нет ни одного выполненного подхода (done=true)")
    if len(set(seen_ex)) != len(seen_ex):
        errors.append(f"{where}: дублирующиеся exercise_id среди entries")


def validate_state(state, log, plan, where: str, errors: list[str]) -> None:
    if not isinstance(state, dict):
        errors.append(f"{where}: состояние не объект")
        return
    for field in STATE_REQUIRED_FIELDS:
        if field not in state:
            errors.append(f"{where}: нет обязательного поля '{field}'")
    if state.get("plan_id") != log.get("plan_id"):
        errors.append(f"{where}: plan_id '{state.get('plan_id')}' не совпадает с логом '{log.get('plan_id')}'")
    if state.get("user_id") != log.get("user_id"):
        errors.append(f"{where}: user_id '{state.get('user_id')}' не совпадает с логом '{log.get('user_id')}'")
    for field in ("last_deload_at", "last_log_at"):
        val = state.get(field)
        if val is not None and not is_date(val):
            errors.append(f"{where}: {field} должна быть YYYY-MM-DD или null (сейчас {val!r})")
    last_log = state.get("last_log_at")
    if is_date(last_log) and is_date(log.get("date")) and last_log > log["date"]:
        errors.append(f"{where}: last_log_at={last_log} позже даты лога {log['date']}")
    ex_states = state.get("exercise_states")
    if not isinstance(ex_states, dict) or not ex_states:
        errors.append(f"{where}: exercise_states должен быть непустым объектом")
        return
    plan_ex_ids = {e["exercise_id"] for d in plan.get("days", []) for e in d.get("exercises", [])
                   if isinstance(e, dict) and isinstance(e.get("exercise_id"), str)}
    missing = sorted(plan_ex_ids - set(ex_states))
    extra = sorted(set(ex_states) - plan_ex_ids)
    if missing:
        errors.append(f"{where}: в exercise_states нет упражнений плана: {missing}")
    if extra:
        errors.append(f"{where}: в exercise_states лишние упражнения: {extra}")
    for ex_id, es in ex_states.items():
        elabel = f"{where}/exercise_states[{ex_id}]"
        if not isinstance(es, dict):
            errors.append(f"{elabel}: состояние упражнения не объект")
            continue
        for field in EXERCISE_STATE_FIELDS:
            if field not in es:
                errors.append(f"{elabel}: нет обязательного поля '{field}'")
        cf = es.get("consecutive_failures")
        if not is_int(cf) or cf < 0:
            errors.append(f"{elabel}: некорректный consecutive_failures {cf!r}")
        sw = es.get("stagnant_weeks")
        if not is_int(sw) or sw < 0:
            errors.append(f"{elabel}: некорректный stagnant_weeks {sw!r}")
        e1rm = es.get("last_e1rm")
        if e1rm is not None and (not is_num(e1rm) or e1rm <= 0):
            errors.append(f"{elabel}: last_e1rm должен быть null или > 0 (сейчас {e1rm!r})")
        lw = es.get("last_weight_kg")
        if lw is not None and (not is_num(lw) or lw < 0):
            errors.append(f"{elabel}: last_weight_kg должен быть null или ≥ 0 (сейчас {lw!r})")


def validate_fixtures(fix_dir: Path, ex_by_id: dict[str, dict], kb_ids: set[str],
                      tax: dict, errors: list[str]) -> dict:
    stats: dict = {"profiles": 0, "plans": 0, "logs": 0, "states": 0, "plan_exercises": 0}

    # --- профили -----------------------------------------------------------
    profiles: dict[str, dict] = {}
    profile_files = sorted((fix_dir / "profiles").glob("*.json"))
    if len(profile_files) != 10:
        errors.append(f"fixtures/profiles: файлов {len(profile_files)}, ожидается 10")
    for path in profile_files:
        where = f"fixtures/profiles/{path.name}"
        profile = load_json(path, errors)
        if profile is None:
            continue
        validate_profile(profile, tax, where, errors, expected_user_id=path.stem)
        uid = profile.get("user_id") if isinstance(profile, dict) else None
        if isinstance(uid, str):
            if uid in profiles:
                errors.append(f"{where}: дублирующийся user_id '{uid}'")
            profiles[uid] = profile
    stats["profiles"] = len(profile_files)

    # --- планы -------------------------------------------------------------
    plans: dict[str, dict] = {}
    plan_infos: dict[str, dict] = {}
    plan_files = sorted((fix_dir / "plans").glob("*.json"))
    if len(plan_files) != 9:
        errors.append(f"fixtures/plans: файлов {len(plan_files)}, ожидается 9")
    for path in plan_files:
        where = f"fixtures/plans/{path.name}"
        plan = load_json(path, errors)
        if plan is None:
            continue
        info = validate_plan(plan, profiles, ex_by_id, kb_ids, tax, where, errors)
        plan_infos[path.stem] = info
        pid = plan.get("plan_id") if isinstance(plan, dict) else None
        if isinstance(pid, str):
            if pid in plans:
                errors.append(f"{where}: дублирующийся plan_id '{pid}'")
            plans[pid] = plan
    stats["plans"] = len(plan_files)
    stats["plan_exercises"] = sum(len(info["exercises"]) for info in plan_infos.values())

    # --- логи и состояния --------------------------------------------------
    log_files = sorted((fix_dir / "logs").glob("*.json"))
    if len(log_files) != 9:
        errors.append(f"fixtures/logs: файлов {len(log_files)}, ожидается 9")
    expected_md_path = fix_dir / "expected.md"
    expected_text = expected_md_path.read_text(encoding="utf-8") if expected_md_path.exists() else ""
    if not expected_text:
        errors.append("fixtures/expected.md: файл не найден или пуст")
    state_files = sorted((fix_dir / "states").glob("*.json"))
    log_stems = {p.stem for p in log_files}
    state_stems = {p.stem for p in state_files}
    if log_stems != state_stems:
        errors.append(
            "fixtures/states: набор файлов не совпадает с логами "
            f"(нет состояний: {sorted(log_stems - state_stems)}, лишние: {sorted(state_stems - log_stems)})"
        )
    if len(state_files) != 9:
        errors.append(f"fixtures/states: файлов {len(state_files)}, ожидается 9")
    for path in log_files:
        where = f"fixtures/logs/{path.name}"
        log = load_json(path, errors)
        if log is None:
            continue
        validate_log(log, ex_by_id, profiles, where, errors, plans=plans, expected_log_id=path.stem)
        if log.get("log_id") != path.stem:
            pass  # уже отмечено в validate_log
        if expected_text and path.stem not in expected_text:
            errors.append(f"fixtures/expected.md: нет описания сценария '{path.stem}'")
        state_path = fix_dir / "states" / path.name
        if state_path.exists():
            state = load_json(state_path, errors)
            plan = plans.get(log.get("plan_id"))
            if state is not None and plan is not None:
                validate_state(state, log, plan, f"fixtures/states/{path.name}", errors)
    stats["logs"] = len(log_files)
    stats["states"] = len(state_files)

    readme = fix_dir / "README.md"
    if not readme.exists():
        errors.append("fixtures/README.md: файл не найден")
    return stats


# ---------------------------------------------------------------------------
# Seed-набор K-3
# ---------------------------------------------------------------------------
def validate_seed(seed_dir: Path, tax: dict, errors: list[str]) -> dict:
    stats: dict = {}
    if not seed_dir.exists():
        errors.append("data/seed: каталог не найден")
        return stats

    # упражнения
    ex_doc = load_json(seed_dir / "exercises.json", errors)
    seed_ex_ids: set[str] = set()
    if ex_doc is not None:
        seed_ex_ids, ex_stats = validate_exercises(ex_doc, tax, "seed/exercises.json", errors)
        stats["exercises"] = ex_stats["count"]
        if not (15 <= ex_stats["count"] <= 20):
            errors.append(f"seed/exercises.json: упражнений {ex_stats['count']}, ожидается 15–20")

    # KB
    kb_ids, kb_stats = validate_kb(seed_dir / "kb", tax, "seed/kb", errors)
    stats["kb_docs"] = kb_stats.get("count", 0)
    if kb_stats.get("count", 0) < 4:
        errors.append(f"seed/kb: документов {kb_stats.get('count', 0)} < 4")

    # продукты и блюда
    products_doc = load_json(seed_dir / "products.json", errors)
    meals_doc = load_json(seed_dir / "meals.json", errors)
    if products_doc is not None and meals_doc is not None:
        pm_stats, _ = validate_products_and_meals(products_doc, meals_doc, tax, "seed", errors, coverage=False)
        stats["products"] = pm_stats.get("products", 0)
        stats["meals"] = pm_stats.get("meals", 0)
        if pm_stats.get("products", 0) < 10:
            errors.append(f"seed/products.json: продуктов {pm_stats.get('products', 0)} < 10")
        if pm_stats.get("meals", 0) < 6:
            errors.append(f"seed/meals.json: блюд {pm_stats.get('meals', 0)} < 6")

    # профили
    profiles_doc = load_json(seed_dir / "profiles.json", errors)
    seed_profiles: dict[str, dict] = {}
    if profiles_doc is not None:
        if not isinstance(profiles_doc, list) or not profiles_doc:
            errors.append("seed/profiles.json: ожидался непустой JSON-массив профилей")
        else:
            if len(profiles_doc) != 2:
                errors.append(f"seed/profiles.json: профилей {len(profiles_doc)}, ожидается 2")
            for idx, profile in enumerate(profiles_doc):
                validate_profile(profile, tax, f"seed/profiles.json[{idx}]", errors)
                uid = profile.get("user_id") if isinstance(profile, dict) else None
                if isinstance(uid, str):
                    if uid in seed_profiles:
                        errors.append(f"seed/profiles.json: дублирующийся user_id '{uid}'")
                    seed_profiles[uid] = profile
            stats["profiles"] = len(profiles_doc)

    # логи
    logs_doc = load_json(seed_dir / "logs.json", errors)
    if logs_doc is not None:
        if not isinstance(logs_doc, list) or not logs_doc:
            errors.append("seed/logs.json: ожидался непустой JSON-массив логов")
        else:
            if len(logs_doc) != 2:
                errors.append(f"seed/logs.json: логов {len(logs_doc)}, ожидается 2")
            ex_map = {e["id"]: e for e in (ex_doc or []) if isinstance(e, dict) and "id" in e}
            seen_log_ids: set[str] = set()
            for idx, log in enumerate(logs_doc):
                validate_log(log, ex_map, seed_profiles, f"seed/logs.json[{idx}]", errors, plans=None)
                lid = log.get("log_id") if isinstance(log, dict) else None
                if isinstance(lid, str):
                    if lid in seen_log_ids:
                        errors.append(f"seed/logs.json: дублирующийся log_id '{lid}'")
                    seen_log_ids.add(lid)
            stats["logs"] = len(logs_doc)

    # toy_queries
    toy_doc = load_json(seed_dir / "toy_queries.json", errors)
    if toy_doc is not None:
        g_stats = validate_golden(
            toy_doc, seed_ex_ids, kb_ids, "seed/toy_queries.json", errors,
            min_queries=SEED_GOLDEN_TOTAL, required_category_min=None,
        )
        stats["toy_queries"] = g_stats.get("queries", 0)
        stats["toy_judgments"] = g_stats.get("judgments", 0)
        if g_stats.get("queries", 0) != SEED_GOLDEN_TOTAL:
            errors.append(f"seed/toy_queries.json: запросов {g_stats.get('queries', 0)}, ожидается {SEED_GOLDEN_TOTAL}")

    # README
    readme = seed_dir / "README.md"
    if not readme.exists():
        errors.append("data/seed/README.md: файл не найден")
    else:
        text = readme.read_text(encoding="utf-8")
        for needle in ("exercises.json", "kb/", "products.json", "meals.json",
                       "profiles.json", "logs.json", "toy_queries.json"):
            if needle not in text:
                errors.append(f"data/seed/README.md: не описан '{needle}'")
    return stats


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def run_validation() -> tuple[list[str], dict]:
    """Выполняет все проверки и возвращает (errors, summary) без печати."""
    errors: list[str] = []
    summary: dict = {}

    # 1. Таксономия и синонимы
    tax, tax_stats = validate_taxonomy_section(errors)
    summary["taxonomy"] = tax_stats

    # 2. Упражнения
    exercises = load_json(DATA / "exercises.json", errors)
    ex_ids: set[str] = set()
    ex_by_id: dict[str, dict] = {}
    if exercises is not None:
        ex_ids, ex_stats = validate_exercises(exercises, tax, "exercises.json", errors)
        ex_by_id = {e["id"]: e for e in exercises if isinstance(e, dict) and isinstance(e.get("id"), str)}
        summary["exercises"] = ex_stats

    # 3. KB
    kb_ids, kb_stats = validate_kb(DATA / "kb", tax, "kb", errors)
    summary["kb"] = kb_stats

    # 4. Продукты и блюда
    products_doc = load_json(DATA / "products.json", errors)
    meals_doc = load_json(DATA / "meals.json", errors)
    if products_doc is not None and meals_doc is not None:
        pm_stats, _ = validate_products_and_meals(products_doc, meals_doc, tax, "data", errors, coverage=True)
        summary["products_meals"] = pm_stats

    # 5. Golden set
    golden_doc = load_json(DATA / "eval" / "retrieval_queries.json", errors)
    if golden_doc is not None:
        summary["golden"] = validate_golden(
            golden_doc, ex_ids, kb_ids, "eval/retrieval_queries.json", errors,
            min_queries=GOLDEN_FULL_TOTAL, required_category_min=GOLDEN_FULL_MIN,
        )
    protocol = ROOT / "reports" / "retrieval_eval_protocol.md"
    if not protocol.exists() or protocol.stat().st_size == 0:
        errors.append("reports/retrieval_eval_protocol.md: файл не найден или пуст")

    # 6. Фикстуры
    summary["fixtures"] = validate_fixtures(DATA / "fixtures", ex_by_id, kb_ids, tax, errors)

    # 7. Seed
    summary["seed"] = validate_seed(DATA / "seed", tax, errors)
    return errors, summary


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    errors, summary = run_validation()

    # --- вывод сводки -------------------------------------------------------
    print("validate_data: сводка")
    t = summary.get("taxonomy", {})
    print(f"  таксономия: {t.get('taxonomy', {})}; словарь: query_terms={t.get('query_terms')}, "
          f"exercise_aliases={t.get('exercise_aliases')}")
    ex = summary.get("exercises", {})
    print(f"  упражнения: {ex.get('count', 0)} (уникальных id {ex.get('unique_ids', 0)}; "
          f"без media_url: {ex.get('no_media', 0)})")
    kb = summary.get("kb", {})
    print(f"  KB: {kb.get('count', 0)} документов {kb.get('by_category', {})}; "
          f"слов {kb.get('words_min', 0)}–{kb.get('words_max', 0)} (среднее {kb.get('words_avg', 0)})")
    pm = summary.get("products_meals", {})
    print(f"  продукты: {pm.get('products', 0)}; блюда: {pm.get('meals', 0)} {pm.get('meal_types', {})}")
    print(f"    теги блюд: {pm.get('tags', {})}")
    print(f"    диеты × основные приёмы: {pm.get('diet_main', {})}")
    g = summary.get("golden", {})
    print(f"  golden set: {g.get('queries', 0)} запросов {g.get('categories', {})}; "
          f"суждений {g.get('judgments', 0)} {g.get('kinds', {})}")
    fx = summary.get("fixtures", {})
    print(f"  фикстуры: профилей {fx.get('profiles', 0)}, планов {fx.get('plans', 0)}, "
          f"логов {fx.get('logs', 0)}, состояний {fx.get('states', 0)}; "
          f"упражнений в планах {fx.get('plan_exercises', 0)}")
    sd = summary.get("seed", {})
    print(f"  seed: упражнений {sd.get('exercises', 0)}, KB {sd.get('kb_docs', 0)}, "
          f"продуктов {sd.get('products', 0)}, блюд {sd.get('meals', 0)}, "
          f"профилей {sd.get('profiles', 0)}, логов {sd.get('logs', 0)}, "
          f"toy-запросов {sd.get('toy_queries', 0)} (суждений {sd.get('toy_judgments', 0)})")

    if errors:
        print(f"\nОШИБКИ ({len(errors)}):")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("\nOK: все данные валидны.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
