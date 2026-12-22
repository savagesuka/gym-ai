"""Вспомогательные функции для тестов AGENT (без conftest — чтобы не конфликтовать с RAG)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from gym_ai.data_access import load_exercises, load_kb_ids  # noqa: E402
from gym_ai.llm.client import MockLLM  # noqa: E402
from gym_ai.local_retrieval import LocalRetrieval  # noqa: E402
from gym_ai.schemas import (  # noqa: E402
    PlanState,
    UserProfile,
    WeekPlan,
    WorkoutLog,
)
from gym_ai.services import GymServices, InMemoryStore  # noqa: E402

FIXTURES = ROOT / "data" / "fixtures"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def fixture_profile(pid: str) -> UserProfile:
    return UserProfile.model_validate(load_json(FIXTURES / "profiles" / f"{pid}.json"))


def fixture_plan(name: str) -> WeekPlan:
    return WeekPlan.model_validate(load_json(FIXTURES / "plans" / f"{name}.json"))


def fixture_log(name: str) -> WorkoutLog:
    return WorkoutLog.model_validate(load_json(FIXTURES / "logs" / f"{name}.json"))


def fixture_state(name: str) -> PlanState:
    return PlanState.model_validate(load_json(FIXTURES / "states" / f"{name}.json"))


def catalog_map() -> dict[str, dict[str, Any]]:
    return {e["id"]: e for e in load_exercises()}


def kb_ids() -> set[str]:
    return set(load_kb_ids())


def full_retrieval() -> LocalRetrieval:
    return LocalRetrieval(
        exercises_path=ROOT / "data" / "exercises.json",
        kb_dir=ROOT / "data" / "kb",
    )


def seed_retrieval() -> LocalRetrieval:
    return LocalRetrieval(
        exercises_path=ROOT / "data" / "seed" / "exercises.json",
        kb_dir=ROOT / "data" / "seed" / "kb",
    )


def make_services(
    profile_ids: tuple[str, ...] = ("p01",),
    plan_name: str | None = "pl_p01_balanced",
    *,
    retrieval: LocalRetrieval | None = None,
    llm: Any = None,
) -> GymServices:
    store = InMemoryStore()
    svc = GymServices(
        use_mocks=True,
        llm=llm if llm is not None else MockLLM(),
        retrieval=retrieval if retrieval is not None else full_retrieval(),
        store=store,
    )
    for pid in profile_ids:
        svc.save_profile(fixture_profile(pid))
    if plan_name is not None:
        plan = fixture_plan(plan_name)
        svc.register_plan(plan)
        svc.set_active_plan(plan.user_id, plan.plan_id)
    return svc
