#!/usr/bin/env python3
"""Seed демо-пользователя ``demo`` в SQLite-хранилище (U-1).

Создаёт профиль Анны (p01: похудение, новичок, 3 дня в неделю, зал), активный
недельный план, 3 недели истории тренировок (логи + результаты адаптации),
записи веса тела, пару сообщений чата и план питания — чтобы дашборд, адаптация
и питание были не пустыми на демо.

Запуск:
    python scripts/seed_demo.py            # создать, если ещё нет
    python scripts/seed_demo.py --reset    # пересоздать демо-пользователя
    python scripts/seed_demo.py --db data/app.db
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from gym_ai.data_access import repo_root  # noqa: E402
from gym_ai.llm.client import MockLLM  # noqa: E402
from gym_ai.local_retrieval import LocalRetrieval  # noqa: E402
from gym_ai.schemas import (  # noqa: E402
    ExerciseLog,
    Readiness,
    SetLog,
    UserProfile,
    WeekPlan,
    WorkoutDay,
    WorkoutLog,
)
from gym_ai.services import GymServices  # noqa: E402
from gym_ai.storage import SqliteStore  # noqa: E402

DEMO_USER_ID = "demo"
DEMO_PLAN_ID = "demo-plan-balanced"
FIXTURE_PROFILE = ROOT / "data" / "fixtures" / "profiles" / "p01.json"
FIXTURE_PLAN = ROOT / "data" / "fixtures" / "plans" / "pl_p01_balanced.json"
SESSION_OFFSETS = (0, 2, 4, 7, 9, 11, 14, 16, 18)
CHAT_SCRIPT = (
    "Привет! Что ты умеешь?",
    "Какой у меня прогресс?",
    "Почему изменился вес?",
)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_demo_services(db_path: str | Path | None = None) -> tuple[GymServices, SqliteStore]:
    """Сервисы в mock-режиме поверх SQLite (без сети и внешних ключей)."""
    store = SqliteStore(db_path)
    services = GymServices(
        use_mocks=True,
        llm=MockLLM(),
        retrieval=LocalRetrieval(
            exercises_path=repo_root() / "data" / "seed" / "exercises.json",
            kb_dir=repo_root() / "data" / "seed" / "kb",
        ),
        store=store,
    )
    return services, store


def _demo_profile() -> UserProfile:
    data = _load_json(FIXTURE_PROFILE)
    data["user_id"] = DEMO_USER_ID
    data["name"] = "Анна"
    return UserProfile.model_validate(data)


def _demo_plan() -> WeekPlan:
    data = _load_json(FIXTURE_PLAN)
    data["user_id"] = DEMO_USER_ID
    data["plan_id"] = DEMO_PLAN_ID
    return WeekPlan.model_validate(data)


def _make_log(session: int, day: WorkoutDay, log_date: date) -> WorkoutLog:
    """Собирает лог тренировки по сценарию недели (верх диапазона / середина)."""
    week = session // 3
    entries: list[ExerciseLog] = []
    for ex in day.exercises:
        reps: list[int] = []
        for set_no in range(ex.sets):
            low, high = ex.rep_min, ex.rep_max
            if week == 1:
                rep = low + (high - low) // 2
            elif week == 2 and session % 3 == 2 and set_no == ex.sets - 1:
                rep = low + (high - low) // 2
            else:
                rep = high
            reps.append(max(low, min(high, rep)))
        rpe = 7.5 if week != 1 else 8.0
        weight = ex.target_weight_kg if ex.target_weight_kg is not None else 0.0
        entries.append(
            ExerciseLog(
                exercise_id=ex.exercise_id,
                target_sets=ex.sets,
                target_rep_min=ex.rep_min,
                target_rep_max=ex.rep_max,
                target_weight_kg=ex.target_weight_kg,
                sets=[
                    SetLog(
                        set_index=idx + 1,
                        weight_kg=weight,
                        reps=rep,
                        rpe=rpe if idx + 1 < ex.sets else rpe + 0.5,
                        done=True,
                    )
                    for idx, rep in enumerate(reps)
                ],
                note="Демо-запись тренировки",
                pain=False,
                pain_location=None,
                substituted_from=None,
            )
        )
    if week == 0:
        readiness = Readiness(sleep_quality=4, soreness=2, energy=4, stress=2)
    elif week == 1:
        readiness = Readiness(sleep_quality=4, soreness=3, energy=4, stress=3)
    else:
        readiness = Readiness(sleep_quality=5, soreness=2, energy=4, stress=2)
    return WorkoutLog(
        log_id=f"demo-log-{session + 1:02d}",
        user_id=DEMO_USER_ID,
        plan_id=DEMO_PLAN_ID,
        day_index=day.day_index,
        date=log_date.isoformat(),
        entries=entries,
        readiness=readiness,
        duration_min=day.estimated_minutes,
        note="Демо-история: 3 недели тренировок по плану.",
    )


def seed_demo(
    db_path: str | Path | None = None,
    *,
    reset: bool = False,
    today: date | None = None,
) -> dict[str, Any]:
    """Создаёт (или пересоздаёт с ``reset=True``) демо-пользователя. Идемпотентно."""
    today = today or date.today()
    services, store = build_demo_services(db_path)
    if store.repo.get_profile(DEMO_USER_ID) is not None:
        if not reset:
            return {
                "created": False,
                "message": "Демо-пользователь уже существует. Используйте --reset, чтобы пересоздать.",
                "stats": store.stats(),
            }
        store.clear_user(DEMO_USER_ID)

    services.save_profile(_demo_profile())
    plan = _demo_plan()
    services.register_plan(plan)
    services.set_active_plan(DEMO_USER_ID, plan.plan_id)

    start = today - timedelta(days=21)
    for session, offset in enumerate(SESSION_OFFSETS):
        day = services.get_today_workout(DEMO_USER_ID)
        if day is None:
            break
        log = _make_log(session, day, start + timedelta(days=offset))
        services.submit_workout(log)

    for days_ago, weight in ((21, 72.0), (14, 71.4), (7, 70.9), (1, 70.5)):
        services.add_body_weight(DEMO_USER_ID, weight, (today - timedelta(days=days_ago)).isoformat())

    for message in CHAT_SCRIPT:
        services.ask_agent(DEMO_USER_ID, message)

    nutrition = services.generate_nutrition_plan(DEMO_USER_ID)

    stats = store.stats()
    return {
        "created": True,
        "user_id": DEMO_USER_ID,
        "plan_id": DEMO_PLAN_ID,
        "db_path": str(store.db_path),
        "workouts": len(services.get_history(DEMO_USER_ID)),
        "weights": len(services.get_progress(DEMO_USER_ID).weight_series),
        "chat_messages": len(services.get_chat_history(DEMO_USER_ID)),
        "nutrition_kcal": nutrition.calories,
        "stats": stats,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Создать демо-пользователя gym-ai в SQLite")
    parser.add_argument("--db", default=None, help="Путь к файлу БД (по умолчанию GYM_DB_PATH или data/app.db)")
    parser.add_argument("--reset", action="store_true", help="Пересоздать демо-пользователя с нуля")
    parser.add_argument("--today", default=None, help="Дата отсчёта истории (YYYY-MM-DD), по умолчанию сегодня")
    args = parser.parse_args(argv)

    today = date.fromisoformat(args.today) if args.today else None
    result = seed_demo(args.db, reset=args.reset, today=today)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
