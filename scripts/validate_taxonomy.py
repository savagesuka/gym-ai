#!/usr/bin/env python3
"""Валидация таксономии и словаря синонимов (D-3).

Проверяет:
  * data/taxonomy.json — обязательные секции, уникальные id, формат id, синонимы;
  * data/synonyms_ru.json — query_terms (>= 60) и exercise_aliases (>= 50):
      - kind из допустимого списка, canonical не пуст и без дублей;
      - canonical ссылается на существующий id (мышцы/оборудование/паттерны/цели/
        теги нагрузки — taxonomy.json; kb_topic — id документов data/kb;
        tag — теги из front-matter KB; difficulty/dietary_tag — taxonomy.json);
      - один и тот же термин в рамках одного kind не может вести к разным сущностям;
      - exercise_aliases ссылаются только на реальные id из data/exercises.json;
      - алиас не конфликтует с name_ru/алиасами другого упражнения.

Запуск: python scripts/validate_taxonomy.py
Код возврата 1 при ошибках. Только стандартная библиотека.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

KIND_SECTIONS = {
    "muscle": "muscle_groups",
    "equipment": "equipment",
    "pattern": "patterns",
    "difficulty": "difficulty",
    "load_tag": "load_tags",
    "goal": "goals",
    "dietary_tag": "dietary_tags",
}
EXTRA_KINDS = {"kb_topic", "tag"}
ALLOWED_KINDS = set(KIND_SECTIONS) | EXTRA_KINDS
REQUIRED_SECTIONS = [
    "muscle_groups", "equipment", "patterns", "difficulty",
    "load_tags", "goals", "dietary_tags",
]
ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower().replace("ё", "е"))


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def kb_ids_and_tags() -> tuple[set[str], set[str]]:
    """Собираем id документов и используемые теги из front-matter KB (без парсера YAML)."""
    ids: set[str] = set()
    tags: set[str] = set()
    kb = DATA / "kb"
    for md in sorted(kb.rglob("*.md")):
        if md.name.lower() == "readme.md":
            continue
        text = md.read_text(encoding="utf-8")
        if not text.startswith("---"):
            continue
        fm = text.split("---", 2)[1]
        for line in fm.splitlines():
            if line.startswith("id:"):
                ids.add(line.split(":", 1)[1].strip())
            elif line.startswith("tags:"):
                raw = line.split(":", 1)[1].strip()
                if raw.startswith("[") and raw.endswith("]"):
                    for item in raw[1:-1].split(","):
                        if item.strip():
                            tags.add(item.strip())
    return ids, tags


def validate() -> tuple[list[str], dict]:
    errors: list[str] = []
    stats: dict = {}

    taxonomy = load_json(DATA / "taxonomy.json")
    synonyms = load_json(DATA / "synonyms_ru.json")
    exercises = load_json(DATA / "exercises.json")

    # --- taxonomy.json -----------------------------------------------------
    if not isinstance(taxonomy.get("version"), str):
        errors.append("taxonomy.json: отсутствует version")

    canonical_ids: dict[str, set[str]] = {}
    for section in REQUIRED_SECTIONS:
        items = taxonomy.get(section)
        if not isinstance(items, list) or not items:
            errors.append(f"taxonomy.json: секция {section} отсутствует или пуста")
            continue
        seen_ids: set[str] = set()
        seen_syn: dict[str, str] = {}
        for item in items:
            if not isinstance(item, dict):
                errors.append(f"taxonomy.json/{section}: элемент не объект: {item!r}")
                continue
            iid = item.get("id")
            if not isinstance(iid, str) or not ID_RE.match(iid):
                errors.append(f"taxonomy.json/{section}: некорректный id {iid!r}")
                continue
            if iid in seen_ids:
                errors.append(f"taxonomy.json/{section}: дублирующийся id {iid}")
            seen_ids.add(iid)
            if not item.get("name_ru"):
                errors.append(f"taxonomy.json/{section}/{iid}: нет name_ru")
            syns = item.get("synonyms")
            if not isinstance(syns, list) or not syns:
                errors.append(f"taxonomy.json/{section}/{iid}: нет synonyms")
                continue
            for syn in syns:
                ns = norm(syn)
                if not ns:
                    errors.append(f"taxonomy.json/{section}/{iid}: пустой синоним")
                    continue
                if ns == norm(iid):
                    continue  # сам id в списке синонимов не конфликт
                if ns in seen_syn and seen_syn[ns] != iid:
                    errors.append(
                        f"taxonomy.json/{section}: синоним '{syn}' одновременно у "
                        f"{seen_syn[ns]} и {iid}"
                    )
                seen_syn[ns] = iid
        canonical_ids[section] = seen_ids
    stats["taxonomy"] = {s: len(canonical_ids.get(s, ())) for s in REQUIRED_SECTIONS}

    kb_ids, kb_tags = kb_ids_and_tags()
    stats["kb_docs"] = len(kb_ids)

    # --- synonyms_ru.json --------------------------------------------------
    query_terms = synonyms.get("query_terms")
    exercise_aliases = synonyms.get("exercise_aliases")
    if not isinstance(query_terms, list):
        errors.append("synonyms_ru.json: нет списка query_terms")
        query_terms = []
    if not isinstance(exercise_aliases, list):
        errors.append("synonyms_ru.json: нет списка exercise_aliases")
        exercise_aliases = []

    if len(query_terms) < 60:
        errors.append(f"synonyms_ru.json: query_terms {len(query_terms)} < 60")
    if len(exercise_aliases) < 50:
        errors.append(f"synonyms_ru.json: exercise_aliases {len(exercise_aliases)} < 50")

    by_kind: dict[str, dict[str, tuple[str, ...]]] = defaultdict(dict)
    for idx, entry in enumerate(query_terms):
        where = f"synonyms_ru.json/query_terms[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: элемент не объект")
            continue
        term = entry.get("term")
        kind = entry.get("kind")
        canonical = entry.get("canonical")
        if not isinstance(term, str) or not term.strip():
            errors.append(f"{where}: пустой term")
            continue
        where = f"synonyms_ru.json/query_terms['{term}']"
        if kind not in ALLOWED_KINDS:
            errors.append(f"{where}: недопустимый kind {kind!r}")
            continue
        if not isinstance(canonical, list) or not canonical:
            errors.append(f"{where}: canonical должен быть непустым списком")
            continue
        if len(set(canonical)) != len(canonical):
            errors.append(f"{where}: дубли в canonical {canonical}")
        for cid in canonical:
            if not isinstance(cid, str):
                errors.append(f"{where}: canonical id не строка: {cid!r}")
                continue
            if kind in KIND_SECTIONS:
                pool = canonical_ids.get(KIND_SECTIONS[kind], set())
                pool_name = KIND_SECTIONS[kind]
            elif kind == "kb_topic":
                pool, pool_name = kb_ids, "data/kb (id документов)"
            else:  # tag
                pool, pool_name = kb_tags, "теги KB"
            if cid not in pool:
                errors.append(f"{where}: canonical '{cid}' не найден в {pool_name}")
        nt = norm(term)
        prev = by_kind[kind].get(nt)
        cur = tuple(sorted(canonical))
        if prev is not None and prev != cur:
            errors.append(
                f"{where}: термин '{term}' (kind={kind}) уже ведёт к {list(prev)}, "
                f"конфликт с {list(cur)}"
            )
        by_kind[kind][nt] = cur

    # Конфликт «сленг → другая сущность» с собственными синонимами taxonomy
    # в том же kind: если термин есть в taxonomy как синоним одного id, он не может
    # вести к другому id (для однозначных kind: muscle/equipment/pattern/goal/load_tag).
    for kind, section in KIND_SECTIONS.items():
        if section not in taxonomy:
            continue
        for item in taxonomy[section]:
            iid = item.get("id")
            for syn in [iid] + list(item.get("synonyms") or []):
                ns = norm(syn)
                mapped = by_kind.get(kind, {}).get(ns)
                if mapped is not None and iid not in mapped:
                    errors.append(
                        f"synonyms_ru.json: термин '{syn}' (kind={kind}) в taxonomy "
                        f"означает '{iid}', а в словаре ведёт к {list(mapped)}"
                    )

    # --- exercise_aliases --------------------------------------------------
    ex_by_id = {e["id"]: e for e in exercises}
    name_to_ids: dict[str, set[str]] = defaultdict(set)
    for ex in exercises:
        name_to_ids[norm(ex["name_ru"])].add(ex["id"])
        for a in ex.get("aliases", []):
            name_to_ids[norm(a)].add(ex["id"])

    alias_map: dict[str, str] = {}
    for idx, entry in enumerate(exercise_aliases):
        where = f"synonyms_ru.json/exercise_aliases[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: элемент не объект")
            continue
        alias = entry.get("alias")
        eid = entry.get("exercise_id")
        if not isinstance(alias, str) or not alias.strip():
            errors.append(f"{where}: пустой alias")
            continue
        where = f"synonyms_ru.json/exercise_aliases['{alias}']"
        if not isinstance(eid, str) or eid not in ex_by_id:
            errors.append(f"{where}: exercise_id '{eid}' отсутствует в exercises.json")
            continue
        na = norm(alias)
        if na in alias_map and alias_map[na] != eid:
            errors.append(
                f"{where}: алиас '{alias}' уже ведёт к {alias_map[na]}, конфликт с {eid}"
            )
        alias_map[na] = eid
        owners = name_to_ids.get(na, set())
        if owners and eid not in owners:
            errors.append(
                f"{where}: алиас '{alias}' совпадает с названием/алиасом упражнения "
                f"{sorted(owners)}, но ведёт к {eid}"
            )

    stats["query_terms"] = len(query_terms)
    stats["query_terms_by_kind"] = {k: len(v) for k, v in sorted(by_kind.items())}
    stats["exercise_aliases"] = len(exercise_aliases)
    stats["exercise_aliases_unique"] = len(alias_map)
    stats["exercises"] = len(exercises)
    return errors, stats


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    errors, stats = validate()
    print("validate_taxonomy: сводка")
    print(f"  taxonomy: {stats['taxonomy']}")
    print(f"  kb docs: {stats['kb_docs']}")
    print(f"  query_terms: {stats['query_terms']} {stats['query_terms_by_kind']}")
    print(
        f"  exercise_aliases: {stats['exercise_aliases']} "
        f"(уникальных {stats['exercise_aliases_unique']}, упражнений {stats['exercises']})"
    )
    if errors:
        print(f"\nОШИБКИ ({len(errors)}):")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("\nOK: таксономия и словарь синонимов согласованы.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
