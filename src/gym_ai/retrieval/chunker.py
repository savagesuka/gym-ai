"""Чанкер KB и карточек упражнений (R-1)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

MAX_CHUNK_TOKENS = 600
OVERLAP_RATIO = 0.15

_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_HEADER_RE = re.compile(r"^#{1,6}\s+")


def estimate_tokens(text: str) -> int:
    """Оценка числа токенов: слова * 1.3 (консервативно для русского)."""
    return int(len(re.findall(r"[\w\-]+", text, flags=re.UNICODE)) * 1.3)


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _parse_scalar(value: str) -> Any:
    value = _strip_quotes(value)
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        items: list[str] = []
        for part in inner.split(","):
            part = _strip_quotes(part.strip())
            if part:
                items.append(part)
        return items
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    return value


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Минимальный парсер YAML front-matter без обязательной зависимости от pyyaml."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text
    meta: dict[str, Any] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = _parse_scalar(value)
    body = "\n".join(lines[end + 1 :]).lstrip("\n")
    return meta, body


def slugify(text: str) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9]+", "-", text)
    return text.strip("-")[:60] or "section"


def _split_long_section(
    section_text: str,
    section_title: str,
    title: str,
    max_tokens: int,
    overlap: float,
) -> list[str]:
    """Делит длинную секцию по абзацам с overlap ~15% от max_tokens."""
    if estimate_tokens(section_text) <= max_tokens:
        return [f"{title} · {section_title}\n{section_text}".strip()]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", section_text) if p.strip()]
    if len(paragraphs) <= 1:
        paragraphs = [p.strip() for p in section_text.splitlines() if p.strip()]

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    overlap_tokens = max(1, int(max_tokens * overlap))

    def flush() -> None:
        nonlocal current, current_tokens
        if current:
            body = "\n\n".join(current).strip()
            chunks.append(f"{title} · {section_title}\n{body}".strip())
            current = []
            current_tokens = 0

    for para in paragraphs:
        para_tokens = estimate_tokens(para)
        if current and current_tokens + para_tokens > max_tokens:
            flush()
            # overlap: взять хвост предыдущего чанка (последние абзацы) до overlap_tokens
            tail: list[str] = []
            tail_tokens = 0
            for prev in reversed(chunks[-1].split("\n\n") if chunks else []):
                prev_tokens = estimate_tokens(prev)
                if tail_tokens + prev_tokens > overlap_tokens:
                    break
                tail.insert(0, prev)
                tail_tokens += prev_tokens
            if tail:
                current = tail
                current_tokens = tail_tokens
        current.append(para)
        current_tokens += para_tokens

    flush()
    return chunks


def split_kb_document(
    text: str,
    source_rel: str,
    max_tokens: int = MAX_CHUNK_TOKENS,
    overlap: float = OVERLAP_RATIO,
) -> list[dict[str, Any]]:
    """Режет KB-документ на чанки по H2-секциям."""
    fm, body = parse_front_matter(text)
    doc_id = str(fm.get("id") or Path(source_rel).stem)
    title = str(fm.get("title") or doc_id)
    category = str(fm.get("category") or "")
    goals = list(fm.get("goals") or [])
    levels = list(fm.get("levels") or [])
    tags = list(fm.get("tags") or [])

    lines = body.splitlines()
    sections: list[tuple[str, str]] = []
    current_title = "Обзор"
    current_lines: list[str] = []
    for line in lines:
        m = _H2_RE.match(line)
        if m:
            if current_lines:
                sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = m.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_title, "\n".join(current_lines).strip()))

    result: list[dict[str, Any]] = []
    for section_title, section_body in sections:
        # убрать H1 из вводной секции, чтобы не дублировать title
        cleaned = "\n".join(
            ln for ln in section_body.splitlines() if not _HEADER_RE.match(ln)
        ).strip()
        if not cleaned:
            continue
        chunks = _split_long_section(cleaned, section_title, title, max_tokens, overlap)
        slug = slugify(section_title)
        for part_idx, chunk_text in enumerate(chunks):
            chunk_id = f"{doc_id}:{slug}" + (f":{part_idx}" if len(chunks) > 1 else "")
            result.append(
                {
                    "id": doc_id,
                    "kind": "knowledge",
                    "title": title,
                    "text": chunk_text,
                    "metadata": {
                        "doc_id": doc_id,
                        "chunk_id": chunk_id,
                        "title": title,
                        "category": category,
                        "goals": goals,
                        "levels": levels,
                        "tags": tags,
                        "section": section_title,
                        "part": part_idx,
                    },
                    "source": f"{source_rel}#{slug}" + (f"-{part_idx}" if len(chunks) > 1 else ""),
                }
            )
    return result


def chunk_kb_dir(
    kb_dir: str | Path,
    max_tokens: int = MAX_CHUNK_TOKENS,
    overlap: float = OVERLAP_RATIO,
) -> list[dict[str, Any]]:
    """Читает все .md из kb_dir и возвращает список чанков."""
    root = Path(kb_dir)
    if not root.exists():
        raise FileNotFoundError(f"KB directory not found: {root}")
    chunks: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        rel = path.relative_to(root).as_posix()
        source_rel = f"kb/{rel}"
        chunks.extend(
            split_kb_document(
                path.read_text(encoding="utf-8"),
                source_rel=source_rel,
                max_tokens=max_tokens,
                overlap=overlap,
            )
        )
    return chunks


def exercise_card_text(exercise: dict[str, Any]) -> str:
    """Текст карточки упражнения по шаблону R-1."""
    aliases = ", ".join(exercise.get("aliases") or [])
    name_ru = exercise.get("name_ru", "")
    name_en = exercise.get("name_en", "")
    primary = ", ".join(exercise.get("primary_muscles") or [])
    secondary = ", ".join(exercise.get("secondary_muscles") or [])
    equipment = ", ".join(exercise.get("equipment") or [])
    pattern = exercise.get("movement_pattern", "")
    difficulty = exercise.get("difficulty", "")
    technique = " ".join(exercise.get("technique") or [])
    mistakes = " ".join(exercise.get("mistakes") or [])
    contraindications = ", ".join(exercise.get("contraindications") or []) or "нет"
    aliases_part = f" ({aliases})" if aliases else ""
    name_part = f"{name_ru}{aliases_part}"
    if name_en and name_en != name_ru:
        name_part = f"{name_part} / {name_en}"
    return (
        f"Упражнение: {name_part}. "
        f"Мышцы: {primary}; {secondary}. "
        f"Оборудование: {equipment}. "
        f"Паттерн: {pattern}. "
        f"Сложность: {difficulty}. "
        f"Техника: {technique}. "
        f"Ошибки: {mistakes}. "
        f"Противопоказания/нагрузка: {contraindications}."
    )


def exercise_document(exercise: dict[str, Any]) -> dict[str, Any]:
    """Один документ на упражнение + метаданные для фильтров."""
    ex_id = str(exercise["id"])
    return {
        "id": ex_id,
        "kind": "exercise",
        "title": str(exercise.get("name_ru") or ex_id),
        "text": exercise_card_text(exercise),
        "metadata": {
            "exercise_id": ex_id,
            "name_en": exercise.get("name_en", ""),
            "aliases": list(exercise.get("aliases") or []),
            "primary_muscles": list(exercise.get("primary_muscles") or []),
            "secondary_muscles": list(exercise.get("secondary_muscles") or []),
            "equipment": list(exercise.get("equipment") or []),
            "movement_pattern": exercise.get("movement_pattern", ""),
            "difficulty": exercise.get("difficulty", ""),
            "load_tags": list(exercise.get("contraindications") or []),
            "substitutes": list(exercise.get("substitutes") or []),
        },
        "source": f"exercises.json#{ex_id}",
    }


def load_exercises(path: str | Path) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("exercises", [])
    return list(data)


def chunk_exercises(path: str | Path) -> list[dict[str, Any]]:
    return [exercise_document(ex) for ex in load_exercises(path)]
