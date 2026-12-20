"""D-1 · Скачивание исходного каталога free-exercise-db в data/raw/.

free-exercise-db распространяется по лицензии Unlicense (public domain):
  https://github.com/yuhonas/free-exercise-db
Скрипт кладёт исходный JSON в data/raw/ (папка в .gitignore), печатает
количество записей и краткую статистику.

Использование:
    python scripts/download_exercises.py [--force] [--out data/raw/exercises_raw.json]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/dist/exercises.json"
DEFAULT_OUT = ROOT / "data" / "raw" / "exercises_raw.json"


def download(url: str, timeout: int = 60) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "gym-ai-data/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("Ожидался JSON-массив упражнений")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Скачать free-exercise-db в data/raw/")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--url", default=SOURCE_URL)
    parser.add_argument("--force", action="store_true", help="перекачать, даже если файл уже есть")
    args = parser.parse_args(argv)

    out: Path = args.out
    out.parent.mkdir(parents=True, exist_ok=True)

    if out.exists() and not args.force:
        data = json.loads(out.read_text(encoding="utf-8"))
        print(f"Файл уже существует: {out} ({len(data)} записей). Используйте --force для перекачки.")
    else:
        data = download(args.url)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Скачано {len(data)} записей -> {out}")

    print("Категории:", dict(Counter(x.get("category", "?") for x in data)))
    print("Оборудование:", dict(Counter(x.get("equipment", "?") for x in data)))
    print("Уровни:", dict(Counter(x.get("level", "?") for x in data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
