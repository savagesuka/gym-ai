#!/usr/bin/env python3
"""D-5 · Пересчёт и проверка шаблонов приёмов пищи (data/meals.json).

Что делает:
  1. Читает data/products.json, data/taxonomy.json, data/meals.json.
  2. Для каждого блюда считает КБЖУ на порцию из ингредиентов (на 100 г продукта).
  3. Выводит теги автоматически:
       - vegan / vegetarian / lactose_free / gluten_free / halal / budget —
         если тег есть у КАЖДОГО ингредиента;
       - quick_15 — если minutes <= 15;
       - high_protein — если белка >= 25 г на порцию.
  4. Проверяет: product_id существуют, граммы > 0, id уникальны, meal_type из
     допустимых, теги из dietary_tags, kcal ≈ 4*P + 9*F + 4*C (±10%).
  5. Проверяет покрытие: >=8 завтраков, >=8 обедов, >=8 ужинов, >=5 перекусов;
     >=10 quick_15; >=10 high_protein; для vegetarian, lactose_free, gluten_free,
     halal — >=2 варианта на каждый основной приём (breakfast/lunch/dinner).
  6. Записывает пересчитанные kcal/protein_g/fat_g/carbs_g/tags обратно в
     data/meals.json (если не указан --check) и печатает сводку.

Запуск: python scripts/build_meals.py [--check]
Код возврата 1 при ошибках. Только стандартная библиотека.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

MEAL_TYPES = ["breakfast", "lunch", "dinner", "snack"]
MAIN_MEALS = ["breakfast", "lunch", "dinner"]
REQUIRED_DIETS = ["vegetarian", "lactose_free", "gluten_free", "halal"]
DERIVED_FROM_PRODUCTS = ["vegan", "vegetarian", "lactose_free", "gluten_free", "halal", "budget"]
TOLERANCE = 0.10
HIGH_PROTEIN_G = 25.0
QUICK_MINUTES = 15


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def compute(meal: dict, products: dict[str, dict], errors: list[str]) -> dict:
    """Возвращает пересчитанные поля блюда; ошибки складывает в errors."""
    mid = meal.get("id", "<без id>")
    totals = {"kcal": 0.0, "protein_g": 0.0, "fat_g": 0.0, "carbs_g": 0.0}
    common_tags: set[str] | None = None
    for ing in meal.get("ingredients", []):
        pid = ing.get("product_id")
        grams = ing.get("grams")
        if pid not in products:
            errors.append(f"meals/{mid}: неизвестный product_id '{pid}'")
            continue
        if not isinstance(grams, (int, float)) or grams <= 0:
            errors.append(f"meals/{mid}: некорректные граммы для '{pid}': {grams!r}")
            continue
        p = products[pid]
        k = grams / 100.0
        for field in totals:
            totals[field] += p[field] * k
        ptags = set(p.get("tags", []))
        common_tags = ptags if common_tags is None else (common_tags & ptags)

    kcal = int(round(totals["kcal"]))
    protein = round(totals["protein_g"], 1)
    fat = round(totals["fat_g"], 1)
    carbs = round(totals["carbs_g"], 1)

    tags: list[str] = []
    for t in DERIVED_FROM_PRODUCTS:
        if common_tags and t in common_tags:
            tags.append(t)
    if isinstance(meal.get("minutes"), (int, float)) and meal["minutes"] <= QUICK_MINUTES:
        tags.append("quick_15")
    if protein >= HIGH_PROTEIN_G:
        tags.append("high_protein")

    # Сверка калорийности с 4/9/4 (по округлённым значениям, как их увидит пользователь)
    macro_kcal = 4 * protein + 9 * fat + 4 * carbs
    if kcal <= 0 or macro_kcal <= 0:
        errors.append(f"meals/{mid}: КБЖУ <= 0 (kcal={kcal}, 4/9/4={macro_kcal:.1f})")
    else:
        diff = abs(kcal - macro_kcal) / kcal
        if diff > TOLERANCE:
            errors.append(
                f"meals/{mid}: kcal={kcal} расходится с 4/9/4={macro_kcal:.1f} "
                f"на {diff:.1%} (> {TOLERANCE:.0%})"
            )
    return {
        "kcal": kcal,
        "protein_g": protein,
        "fat_g": fat,
        "carbs_g": carbs,
        "tags": tags,
        "macro_kcal": macro_kcal,
    }


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Пересчёт КБЖУ блюд из products.json")
    parser.add_argument("--check", action="store_true", help="только проверить, не записывать файл")
    args = parser.parse_args()

    errors: list[str] = []
    products_doc = load_json(DATA / "products.json")
    taxonomy = load_json(DATA / "taxonomy.json")
    meals_doc = load_json(DATA / "meals.json")

    products = {p["id"]: p for p in products_doc["products"]}
    if len(products) != len(products_doc["products"]):
        errors.append("products.json: дублирующиеся id продуктов")
    allowed_tags = {t["id"] for t in taxonomy["dietary_tags"]}
    product_tag_ids = {t for p in products.values() for t in p.get("tags", [])}
    for t in sorted(product_tag_ids - allowed_tags):
        errors.append(f"products.json: тег '{t}' отсутствует в taxonomy.dietary_tags")
    for p in products.values():
        for field in ("kcal", "protein_g", "fat_g", "carbs_g"):
            if not isinstance(p.get(field), (int, float)) or p[field] < 0:
                errors.append(f"products/{p.get('id')}: некорректное поле {field}={p.get(field)!r}")
        if p["kcal"] <= 0:
            errors.append(f"products/{p.get('id')}: kcal <= 0")
        # Примечание: для продуктов сверка kcal с 4/9/4 не требуется — у овощей
        # вклад клетчатки даёт меньшую калорийность, чем 4 ккал/г углеводов.
        # Проверка 4/9/4 ±10% выполняется для готовых блюд (см. compute()).

    meals = meals_doc.get("meals", [])
    ids = Counter(m.get("id") for m in meals)
    for mid, n in ids.items():
        if n > 1:
            errors.append(f"meals: дублирующийся id '{mid}'")

    out_meals = []
    for meal in meals:
        mid = meal.get("id", "<без id>")
        if meal.get("meal_type") not in MEAL_TYPES:
            errors.append(f"meals/{mid}: недопустимый meal_type {meal.get('meal_type')!r}")
        if not isinstance(meal.get("minutes"), (int, float)) or meal["minutes"] <= 0:
            errors.append(f"meals/{mid}: некорректное minutes {meal.get('minutes')!r}")
        if not meal.get("ingredients"):
            errors.append(f"meals/{mid}: пустой список ингредиентов")
        if not meal.get("instructions_short"):
            errors.append(f"meals/{mid}: нет instructions_short")
        res = compute(meal, products, errors)
        for t in res["tags"]:
            if t not in allowed_tags:
                errors.append(f"meals/{mid}: тег '{t}' отсутствует в taxonomy.dietary_tags")
        out_meals.append({
            "id": meal.get("id"),
            "name": meal.get("name"),
            "meal_type": meal.get("meal_type"),
            "kcal": res["kcal"],
            "protein_g": res["protein_g"],
            "fat_g": res["fat_g"],
            "carbs_g": res["carbs_g"],
            "tags": res["tags"],
            "ingredients": meal.get("ingredients"),
            "minutes": meal.get("minutes"),
            "instructions_short": meal.get("instructions_short"),
        })

    # --- покрытие ---------------------------------------------------------
    by_type = Counter(m["meal_type"] for m in out_meals)
    tag_count = Counter(t for m in out_meals for t in m["tags"])
    for mt in MEAL_TYPES:
        need = 8 if mt in MAIN_MEALS else 5
        if by_type[mt] < need:
            errors.append(f"покрытие: {mt} = {by_type[mt]} < {need}")
    if len(out_meals) < 28 or len(out_meals) > 32:
        errors.append(f"покрытие: блюд {len(out_meals)}, нужно 28–32")
    if tag_count["quick_15"] < 10:
        errors.append(f"покрытие: quick_15 = {tag_count['quick_15']} < 10")
    if tag_count["high_protein"] < 10:
        errors.append(f"покрытие: high_protein = {tag_count['high_protein']} < 10")
    for diet in REQUIRED_DIETS:
        for mt in MAIN_MEALS:
            n = sum(1 for m in out_meals if m["meal_type"] == mt and diet in m["tags"])
            if n < 2:
                errors.append(f"покрытие: {diet} × {mt} = {n} < 2")

    # --- вывод ------------------------------------------------------------
    print("build_meals: блюдо → КБЖУ → теги")
    print(f"{'id':44s} {'тип':9s} {'ккал':>5s} {'Б':>5s} {'Ж':>5s} {'У':>5s}  теги")
    for m in out_meals:
        print(
            f"{m['id']:44s} {m['meal_type']:9s} {m['kcal']:5d} {m['protein_g']:5.1f} "
            f"{m['fat_g']:5.1f} {m['carbs_g']:5.1f}  {','.join(m['tags'])}"
        )
    print("\nПокрытие по типам:", dict(by_type))
    print("Покрытие по тегам:", {k: tag_count[k] for k in sorted(tag_count)})
    print("Диеты × основные приёмы:")
    for diet in REQUIRED_DIETS:
        row = {mt: sum(1 for m in out_meals if m["meal_type"] == mt and diet in m["tags"]) for mt in MAIN_MEALS}
        print(f"  {diet:13s} {row}")
    print(f"Продуктов: {len(products)}, блюд: {len(out_meals)}")

    if errors:
        print(f"\nОШИБКИ ({len(errors)}):")
        for e in errors:
            print(f"  - {e}")
        return 1

    if not args.check:
        out_doc = {
            "version": meals_doc.get("version", "1.0"),
            "note": meals_doc.get("note", ""),
            "meals": out_meals,
        }
        with (DATA / "meals.json").open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(out_doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("\nOK: data/meals.json пересчитан и записан.")
    else:
        print("\nOK: проверка пройдена (файл не изменялся).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
