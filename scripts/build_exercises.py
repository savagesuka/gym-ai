"""D-2 · Сборка каталога упражнений data/exercises.json из free-exercise-db.

Конвейер:
  1. Читает data/raw/exercises_raw.json (если нет — вызывает download_exercises.py).
  2. Берёт отобранные упражнения из data/manual/selected_exercises.json
     (ручной отбор + русские названия, алиасы, переопределения полей).
  3. Переводит названия и инструкции на русский (Google Translate gtx как
     fallback-переводчик; результаты кэшируются в data/source_cache/translations.json,
     поэтому повторная сборка офлайн воспроизводима). Ручные названия/алиасы из
     selected_exercises.json имеют приоритет над машинным переводом.
  4. Сжимает технику до 4–7 шагов, добавляет «частые ошибки» по шаблонам паттерна.
  5. Расставляет теги нагрузки (contraindications) по правилам.
  6. Считает substitutes: тот же movement_pattern + хотя бы одна общая основная мышца,
     приоритет — то же оборудование, сортировка по пересечению мышц.
  7. Пишет data/exercises.json (JSON-массив) и печатает статистику покрытия.

Использование:
    python scripts/build_exercises.py [--offline] [--out data/exercises.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "exercises_raw.json"
SELECTED = ROOT / "data" / "manual" / "selected_exercises.json"
TAXONOMY = ROOT / "data" / "taxonomy.json"
CACHE = ROOT / "data" / "source_cache" / "translations.json"
OUT = ROOT / "data" / "exercises.json"
MEDIA_BASE = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/"
SOURCE_NAME = "free-exercise-db"
LICENSE = "Unlicense"

# ---------------------------------------------------------------------------
# Маппинг справочников источника в таксономию
# ---------------------------------------------------------------------------
EQUIPMENT_MAP = {
    "body only": "bodyweight",
    "barbell": "barbell",
    "dumbbell": "dumbbell",
    "cable": "cable",
    "machine": "machine",
    "kettlebells": "kettlebell",
    "bands": "bands",
    "e-z curl bar": "barbell",
    "exercise ball": "home_basic",
    "medicine ball": "home_basic",
    "other": "home_basic",
}
MUSCLE_MAP = {
    "chest": "chest",
    "lats": "back_lats",
    "middle back": "back_upper",
    "traps": "back_upper",
    "lower back": "lower_back",
    "quadriceps": "quads",
    "hamstrings": "hamstrings",
    "glutes": "glutes",
    "calves": "calves",
    "biceps": "biceps",
    "triceps": "triceps",
    "forearms": "forearms",
    "abdominals": "abs",
    "obliques": "obliques",
}
LEVEL_MAP = {"beginner": "beginner", "intermediate": "intermediate", "expert": "advanced"}

BENCH_KEYWORDS = (
    "bench press", "dumbbell fly", "incline", "decline", "pullover", "seated triceps press",
    "concentration", "lying triceps", "skullcrusher", "preacher", "lying leg raise", "hip thrust",
    "wrist curl",
)

# ---------------------------------------------------------------------------
# Шаблоны «частые ошибки» по паттернам движения
# ---------------------------------------------------------------------------
MISTAKES_BY_PATTERN: dict[str, list[str]] = {
    "horizontal_push": [
        "Не разводите локти строго в стороны — это создаёт лишнюю нагрузку на плечевые суставы.",
        "Не отрывайте таз от скамьи и не пружиньте корпусом.",
        "Опускайте вес подконтрольно, без резкого падения на грудь.",
        "Не выпрямляйте локти до жёсткого щелчка в верхней точке.",
    ],
    "vertical_push": [
        "Не прогибайте поясницу — держите пресс и ягодицы в напряжении.",
        "Не выталкивайте вес ногами и не помогайте корпусом.",
        "Не разводите локти слишком широко: ведите их чуть вперёд.",
        "Опускайте вес подконтрольно, не роняя его на плечи.",
    ],
    "horizontal_pull": [
        "Не округляйте поясницу — наклоняйтесь за счёт таза, сохраняя спину нейтральной.",
        "Не тяните вес рывком корпусом: работайте лопатками и руками.",
        "Не разворачивайте корпус вслед за весом.",
        "Тяните локти назад и вниз, а не вверх к плечам.",
    ],
    "vertical_pull": [
        "Не раскачивайтесь и не используйте инерцию — тянитесь грудью к перекладине или рукояти.",
        "Не сводите плечи к ушам: опускайте лопатки вниз.",
        "Не делайте неполную амплитуду: разгибайте руки почти полностью.",
        "Не тяните подбородок вперёд — подтягивайтесь за счёт спины.",
    ],
    "squat": [
        "Не отрывайте пятки от пола и не заваливайте колени внутрь.",
        "Не округляйте поясницу в нижней точке — опускайтесь до комфортной глубины.",
        "Не выпрямляйте колени рывком и не блокируйте их в верхней точке.",
        "Держите корпус жёстким: не наклоняйтесь чрезмерно вперёд.",
    ],
    "hinge": [
        "Не округляйте спину: таз уходит назад, позвоночник остаётся нейтральным.",
        "Не сгибайте колени слишком сильно — это не приседание.",
        "Не делайте рывок в нижней точке — опускайте вес подконтрольно.",
        "Не разгибайтесь за счёт поясницы: работают ягодицы и задняя поверхность бедра.",
    ],
    "lunge": [
        "Не заваливайте колено передней ноги внутрь и не роняйте его на пол.",
        "Не наклоняйте корпус вперёд — держите его вертикально.",
        "Не делайте слишком короткий шаг: колено не должно уходить далеко за носок.",
        "Не прыгайте корпусом вверх-вниз — опускайтесь плавно.",
    ],
    "carry": [
        "Не сутультесь: держите плечи опущенными, а пресс в напряжении.",
        "Не задерживайте дыхание — дышите ровно на каждом шаге.",
        "Не берите слишком большой вес в ущерб технике ходьбы.",
        "Не наклоняйтесь набок — держите корпус вертикально.",
    ],
    "core": [
        "Не задерживайте дыхание: выдыхайте на усилии.",
        "Не тяните голову руками и не напрягайте шею.",
        "Не используйте инерцию — выполняйте движение медленно и подконтрольно.",
        "Не выпячивайте живот: держите поясницу прижатой, если это возможно.",
    ],
    "isolation": [
        "Не помогайте корпусом и не раскачивайте вес.",
        "Не делайте движение рывком — контролируйте обе фазы.",
        "Не сокращайте амплитуду: работайте в полном доступном диапазоне.",
        "Не берите слишком большой вес в ущерб технике.",
    ],
}

# Дополнительные шаги техники, если в источнике после чистки осталось <4 шагов
PATTERN_CUES: dict[str, list[str]] = {
    "horizontal_push": [
        "Дышите ровно: вдох при опускании, выдох на усилии.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "vertical_push": [
        "Дышите ровно: вдох перед жимом, выдох на подъёме.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "horizontal_pull": [
        "Дышите ровно: выдох на подтягивании, вдох при возврате.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "vertical_pull": [
        "Дышите ровно: выдох на подтягивании, вдох при опускании.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "squat": [
        "Дышите ровно: вдох перед опусканием, выдох на подъёме.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "hinge": [
        "Дышите ровно: вдох перед наклоном, выдох на разгибании.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "lunge": [
        "Дышите ровно: вдох при опускании, выдох на подъёме.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "carry": [
        "Идите короткими контролируемыми шагами, сохраняя осанку.",
        "Выполните необходимое количество отрезков, сохраняя технику до конца.",
    ],
    "core": [
        "Дышите ровно, не задерживайте дыхание.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
    "isolation": [
        "Дышите ровно: выдох на усилии, вдох при возврате.",
        "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
    ],
}

# ---------------------------------------------------------------------------
# Перевод (gtx) с кэшем
# ---------------------------------------------------------------------------
class Translator:
    def __init__(self, cache_path: Path, offline: bool = False):
        self.cache_path = cache_path
        self.offline = offline
        self.cache: dict[str, str] = {}
        if cache_path.exists():
            self.cache = json.loads(cache_path.read_text(encoding="utf-8"))
        self._dirty = False

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def _request(self, text: str) -> str:
        url = (
            "https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=ru&dt=t&q="
            + urllib.parse.quote(text)
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 gym-ai-data"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return "".join(seg[0] for seg in data[0])

    def translate_many(self, texts: list[str]) -> list[str]:
        """Переводит список строк; одна сетевая операция на пачку (строки через \\n)."""
        keys = [self._key(t) for t in texts]
        missing_idx = [i for i, k in enumerate(keys) if k not in self.cache]
        if missing_idx:
            if self.offline:
                raise RuntimeError(
                    f"Нет перевода для {len(missing_idx)} строк в кэше, а запущен --offline"
                )
            missing = [texts[i] for i in missing_idx]
            translated = self._translate_uncached(missing)
            for i, tr in zip(missing_idx, translated):
                self.cache[keys[i]] = tr
            self._dirty = True
        return [self.cache[k] for k in keys]

    def _translate_uncached(self, texts: list[str]) -> list[str]:
        clean = [re.sub(r"\s+", " ", t).strip() for t in texts]
        if len(clean) == 1:
            time.sleep(0.05)
            return [self._request(clean[0])]
        joined = "\n".join(clean)
        time.sleep(0.05)
        try:
            out = self._request(joined)
            lines = [ln.strip() for ln in out.split("\n") if ln.strip()]
            if len(lines) == len(clean):
                return lines
        except Exception as exc:  # noqa: BLE001
            print(f"  [warn] пакетный перевод не удался ({exc}), перевожу по строкам", file=sys.stderr)
        result = []
        for t in clean:
            time.sleep(0.08)
            result.append(self._request(t))
        return result

    def save(self) -> None:
        if self._dirty:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(
                json.dumps(self.cache, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8"
            )


# ---------------------------------------------------------------------------
# Правила вывода полей
# ---------------------------------------------------------------------------
def slugify(name: str) -> str:
    s = name.lower().replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def map_muscles(muscles: list[str], name_en: str, is_primary: bool) -> list[str]:
    out: list[str] = []
    n = name_en.lower()
    for m in muscles:
        if m == "shoulders":
            if "rear" in n or "reverse fly" in n or "face pull" in n or "pull apart" in n:
                mapped = "shoulders_rear"
            elif "lateral" in n and "front" not in n:
                mapped = "shoulders_side"
            else:
                mapped = "shoulders_front"
        else:
            mapped = MUSCLE_MAP.get(m)
        if mapped and mapped not in out:
            out.append(mapped)
    return out


def infer_pattern(name_en: str, primary: list[str], category: str) -> str:
    n = name_en.lower()
    if any(k in n for k in ("farmer", "rickshaw", "yoke walk")):
        return "carry"
    if any(k in n for k in ("plank", "side bridge", "crunch", "sit-up", "leg raise", "knee raise",
                            "rollout", "twist", "dead bug", "mountain climber", "pallof", "wood chop",
                            "jackknife", "ab ")):
        return "core"
    if any(k in n for k in ("lunge", "split squat", "step up", "step-up")):
        return "lunge"
    if "squat" in n or "leg press" in n:
        return "squat"
    if any(k in n for k in ("deadlift", "good morning", "hip thrust", "glute bridge", "swing",
                            "pull through", "hyperextension", "clean", "snatch", "pullover",
                            "rack pull")):
        return "hinge"
    if any(k in n for k in ("shoulder press", "military", "arnold", "push press", "thruster",
                            "handstand", "overhead press", "jerk")):
        return "vertical_push"
    if any(k in n for k in ("bench press", "push-up", "pushup", "push up", "fly", "flye", "crossover",
                            "chest press", "dips", "floor press")):
        return "horizontal_push"
    if "press" in n and not any(
        k in n for k in ("triceps", "shoulder", "military", "overhead", "arnold", "push press",
                         "leg press", "calf", "preacher", "skullcrusher")
    ):
        return "horizontal_push"
    if any(k in n for k in ("pulldown", "pull-up", "pullup", "chin-up", "pull up")):
        return "vertical_pull"
    if any(k in n for k in ("row", "shrug")) and "shrug" not in n:
        return "horizontal_pull"
    return "isolation"


def resolve_equipment(entry: dict, src: dict) -> list[str]:
    if entry.get("equipment"):
        return list(entry["equipment"])
    n = entry["src"].lower()
    eq = EQUIPMENT_MAP.get(src.get("equipment", "other"), "home_basic")
    out = [eq]
    if any(k in n for k in BENCH_KEYWORDS) and "bench" not in out and "home_basic" not in out:
        # скамья нужна для жимов/разводок/скамеечных вариантов, кроме вариантов с пола/стоя
        if not any(k in n for k in ("floor", "standing", "one arm", "one-arm")):
            out.append("bench")
    return out


def load_tag_rules(name_en: str, pattern: str, category: str, extra: list[str]) -> list[str]:
    n = name_en.lower()
    tags: set[str] = set(extra or [])
    # knee_load
    if pattern in ("squat", "lunge"):
        tags.add("knee_load")
    if any(k in n for k in ("leg extension", "leg press", "pistol", "hack squat", "step up", "jump", "sissy")):
        tags.add("knee_load")
    # lower_back_load
    if pattern == "hinge":
        tags.add("lower_back_load")
    if any(k in n for k in ("deadlift", "good morning", "bent over", "t-bar", "rack pull",
                            "hyperextension", "ab rollout", "pull through", "back extension")):
        tags.add("lower_back_load")
    if pattern == "squat" and not any(k in n for k in ("leg press", "hack squat", "smith", "box")):
        tags.add("lower_back_load")
    # shoulder_overhead
    if pattern == "vertical_push" or any(
        k in n for k in ("overhead", "upright row", "upright barbell row", "snatch", "clean and press",
                         "thruster", "halo", "military press", "arnold")
    ):
        tags.add("shoulder_overhead")
    # wrist_load
    if any(k in n for k in ("push-up", "pushup", "push up", "handstand", "wrist", "front barbell squat",
                            "front squat", "overhead squat", "ab rollout")):
        tags.add("wrist_load")
    # high_impact
    if category == "plyometrics" or any(k in n for k in ("jump", "sprint", "plyo")):
        tags.add("high_impact")
    return sorted(tags)


BOILERPLATE_RE = re.compile(
    r"(повтор\w*.*(рекомендуем|желаем|необходим|заданн|указанн|нужн)\w*\s+количеств|"
    r"повторите упражнение|повторяйте упражнение|повторяйте для|повторите для|"
    r"^повтор\w*\.?$)",
    re.IGNORECASE,
)


def clean_steps(translated: list[str]) -> list[str]:
    steps: list[str] = []
    for raw in translated:
        s = re.sub(r"^\s*\d+[.)]\s*", "", raw).strip()
        if not s or BOILERPLATE_RE.search(s):
            continue
        steps.append(s)
    return steps


GENERIC_CUES = [
    "Дышите ровно: выдох на усилии, вдох при возврате в исходное положение.",
    "Контролируйте движение на всей амплитуде и не используйте инерцию.",
    "Выполните необходимое количество подходов, сохраняя технику до последнего повтора.",
]


def compress_technique(steps: list[str], pattern: str) -> list[str]:
    steps = clean_steps(steps)
    if len(steps) > 7:
        steps = steps[:7]
    if len(steps) < 4:
        for cue in [*PATTERN_CUES[pattern], *GENERIC_CUES]:
            if cue not in steps:
                steps.append(cue)
            if len(steps) >= 4:
                break
    return steps[:7]


# ---------------------------------------------------------------------------
# Сборка
# ---------------------------------------------------------------------------
def build(offline: bool = False) -> list[dict]:
    if not RAW.exists():
        raise SystemExit(
            f"Нет {RAW}. Сначала выполните: python scripts/download_exercises.py"
        )
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    by_name = {x["name"]: x for x in raw}
    selected = json.loads(SELECTED.read_text(encoding="utf-8"))
    taxonomy = json.loads(TAXONOMY.read_text(encoding="utf-8"))
    valid_muscles = {x["id"] for x in taxonomy["muscle_groups"]}
    valid_equipment = {x["id"] for x in taxonomy["equipment"]}
    valid_patterns = {x["id"] for x in taxonomy["patterns"]}
    valid_load = {x["id"] for x in taxonomy["load_tags"]}
    valid_levels = {x["id"] for x in taxonomy["difficulty"]}

    missing = [e["src"] for e in selected if e["src"] not in by_name]
    if missing:
        raise SystemExit("В selected_exercises.json есть имена, которых нет в источнике:\n  " + "\n  ".join(missing))

    translator = Translator(CACHE, offline=offline)

    # 1) Перевод: имя + инструкции — одной пачкой на упражнение
    translations: dict[str, list[str]] = {}
    for entry in selected:
        src = by_name[entry["src"]]
        instructions = [re.sub(r"\s+", " ", s).strip() for s in src.get("instructions", []) if s.strip()]
        name_key = "name::" + entry["src"]
        texts = [entry["src"]] + instructions
        result = translator.translate_many(texts)
        translations[name_key] = result
    translator.save()

    exercises: list[dict] = []
    seen_ids: set[str] = set()
    for entry in selected:
        src = by_name[entry["src"]]
        name_en = src["name"]
        name_ru = entry["ru"].strip()
        ex_id = entry.get("id") or slugify(name_en)
        if ex_id in seen_ids:
            raise SystemExit(f"Дублирующийся id упражнения: {ex_id} ({name_en})")
        seen_ids.add(ex_id)

        tr = translations["name::" + name_en]
        src_instructions = [s for s in src.get("instructions", []) if s.strip()]
        translated_steps = tr[1 : 1 + len(src_instructions)]

        primary = entry.get("primary") or map_muscles(src.get("primaryMuscles", []), name_en, True)
        secondary = entry.get("secondary") or map_muscles(src.get("secondaryMuscles", []), name_en, False)
        if entry.get("primary") is None and not primary:
            raise SystemExit(f"Не удалось определить основные мышцы для {name_en}")
        secondary = [m for m in secondary if m not in primary]

        equipment = resolve_equipment(entry, src)
        pattern = entry.get("pattern") or infer_pattern(name_en, primary, src.get("category", ""))
        difficulty = entry.get("difficulty") or LEVEL_MAP.get(src.get("level", "beginner"), "beginner")

        for m in primary + secondary:
            if m not in valid_muscles:
                raise SystemExit(f"{ex_id}: неизвестная мышца {m}")
        for eq in equipment:
            if eq not in valid_equipment:
                raise SystemExit(f"{ex_id}: неизвестное оборудование {eq}")
        if pattern not in valid_patterns:
            raise SystemExit(f"{ex_id}: неизвестный паттерн {pattern}")
        if difficulty not in valid_levels:
            raise SystemExit(f"{ex_id}: неизвестная сложность {difficulty}")

        technique = compress_technique(translated_steps, pattern)
        mistakes = MISTAKES_BY_PATTERN[pattern][:4]
        load_tags = load_tag_rules(name_en, pattern, src.get("category", ""), entry.get("tags", []))
        for t in load_tags:
            if t not in valid_load:
                raise SystemExit(f"{ex_id}: неизвестный тег нагрузки {t}")

        images = src.get("images") or []
        media_url = MEDIA_BASE + urllib.parse.quote(images[0]) if images else ""

        aliases: list[str] = []
        for a in [*entry.get("aliases", []), name_en]:
            a = a.strip()
            if a and a.lower() != name_ru.lower() and a not in aliases:
                aliases.append(a)

        exercises.append({
            "id": ex_id,
            "name_ru": name_ru,
            "name_en": name_en,
            "aliases": aliases,
            "primary_muscles": primary,
            "secondary_muscles": secondary,
            "equipment": equipment,
            "movement_pattern": pattern,
            "difficulty": difficulty,
            "technique": technique,
            "mistakes": mistakes,
            "contraindications": load_tags,
            "substitutes": [],
            "media_url": media_url,
            "source": SOURCE_NAME,
            "license": LICENSE,
        })

    # 2) substitutes
    by_id = {e["id"]: e for e in exercises}
    for ex in exercises:
        prim = set(ex["primary_muscles"])
        sec = set(ex["secondary_muscles"])
        eq = set(ex["equipment"])
        scored: list[tuple[tuple, str]] = []
        for other in exercises:
            if other["id"] == ex["id"]:
                continue
            other_prim = set(other["primary_muscles"])
            common_prim = prim & other_prim
            same_pattern = other["movement_pattern"] == ex["movement_pattern"]
            if not (same_pattern and common_prim):
                continue
            key = (
                len(common_prim) * 2 + len(prim & set(other["secondary_muscles"])) + len(sec & other_prim),
                1 if (eq & set(other["equipment"])) else 0,
                1 if same_pattern else 0,
            )
            scored.append((key, other["id"]))
        scored.sort(key=lambda t: (-t[0][0], -t[0][1], -t[0][2], t[1]))
        subs = [i for _, i in scored[:4]]
        # добор до 2 замен: та же основная мышца, если по правилу не хватило
        if len(subs) < 2:
            for other in exercises:
                if other["id"] == ex["id"] or other["id"] in subs:
                    continue
                if prim & set(other["primary_muscles"]):
                    subs.append(other["id"])
                if len(subs) >= 2:
                    break
        ex["substitutes"] = subs[:4]

    return exercises


def print_stats(exercises: list[dict]) -> None:
    print(f"Всего упражнений: {len(exercises)}")
    for field in ("primary_muscles", "equipment", "movement_pattern", "difficulty", "contraindications"):
        c: Counter = Counter()
        for e in exercises:
            vals = e[field] if isinstance(e[field], list) else [e[field]]
            for v in vals:
                c[v] += 1
        print(f"\n{field}:")
        for k, v in c.most_common():
            print(f"  {k:22s} {v}")
    n_sub = sum(1 for e in exercises if len(e["substitutes"]) >= 2)
    n_tech = sum(1 for e in exercises if 4 <= len(e["technique"]) <= 7)
    print(f"\nС 2+ заменами: {n_sub}/{len(exercises)}; техника 4–7 шагов: {n_tech}/{len(exercises)}")
    print(f"Уникальных id: {len({e['id'] for e in exercises})}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Собрать data/exercises.json")
    parser.add_argument("--offline", action="store_true", help="только кэш переводов, без сети")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    exercises = build(offline=args.offline)
    args.out.write_text(json.dumps(exercises, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Записано {len(exercises)} упражнений -> {args.out}")
    print_stats(exercises)
    return 0


if __name__ == "__main__":
    sys.exit(main())
