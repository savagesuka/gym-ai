"""Фасад gym-ai (K-2): единая точка входа UI и агента + in-memory mock-store."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .agent import adaptation as adaptation_mod
from .agent import nutrition as nutrition_mod
from .agent import orchestrator as orchestrator_mod
from .agent import planner as planner_mod
from .data_access import load_exercises, repo_root
from .domain import nutrition as nutrition_domain
from .llm.client import build_llm
from .local_retrieval import LocalRetrieval
from .schemas import (
    AdaptationResult,
    AgentReply,
    BodyWeightEntry,
    Change,
    NutritionPlan,
    PlanState,
    ProfileCalculations,
    ProgressSummary,
    UserProfile,
    WeekPlan,
    WorkoutDay,
    WorkoutLog,
)


def _today_iso() -> str:
    return date.today().isoformat()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class InMemoryStore:
    """Простое хранилище для mock-режима K-2 и тестов (U-1 заменит на SQLite)."""

    profiles: dict[str, UserProfile] = field(default_factory=dict)
    plans: dict[str, WeekPlan] = field(default_factory=dict)
    plan_options: dict[str, list[str]] = field(default_factory=dict)
    active_plans: dict[str, str] = field(default_factory=dict)
    plan_states: dict[str, PlanState] = field(default_factory=dict)
    logs: list[WorkoutLog] = field(default_factory=list)
    adaptations: dict[str, list[AdaptationResult]] = field(default_factory=dict)
    nutrition_plans: dict[str, NutritionPlan] = field(default_factory=dict)
    chat_history: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    body_weights: dict[str, list[BodyWeightEntry]] = field(default_factory=dict)


class GymServices:
    """Фасад сервисов: профиль, планы, тренировки, питание, чат, прогресс."""

    def __init__(
        self,
        *,
        use_mocks: bool | None = None,
        llm: Any = None,
        retrieval: Any = None,
        store: InMemoryStore | None = None,
        seed: bool | None = None,
        root: str | Path | None = None,
    ) -> None:
        if use_mocks is None:
            use_mocks = os.getenv("USE_MOCKS", "1").strip() != "0"
        self.use_mocks = bool(use_mocks)
        self.root = Path(root) if root is not None else repo_root()
        self.store = store if store is not None else InMemoryStore()
        default_seed = store is None and self.use_mocks
        self.llm = llm if llm is not None else build_llm()
        self.retrieval = retrieval if retrieval is not None else self._build_retrieval()
        self.last_diagnostics: dict[str, Any] = {}
        if seed is None:
            seed = default_seed
        if seed:
            self._load_seed_profiles()

    # --- инициализация -------------------------------------------------
    def _build_retrieval(self) -> Any:
        if self.use_mocks:
            return LocalRetrieval(
                exercises_path=self.root / "data" / "seed" / "exercises.json",
                kb_dir=self.root / "data" / "seed" / "kb",
            )
        try:
            from gym_ai.retrieval.retrieval_service import RetrievalService
        except Exception as exc:  # pragma: no cover - зависит от мержа PR RAG
            raise RuntimeError(
                "Реальный retrieval недоступен (нет gym_ai.retrieval). "
                "Смержите PR RAG или используйте USE_MOCKS=1."
            ) from exc
        index_dir = os.getenv("INDEX_DIR", "artifacts/index")
        return RetrievalService(index_dir=index_dir)

    def _load_seed_profiles(self) -> None:
        import json

        path = self.root / "data" / "seed" / "profiles.json"
        if not path.exists():
            return
        for item in json.loads(path.read_text(encoding="utf-8")):
            profile = UserProfile.model_validate(item)
            self.store.profiles[profile.user_id] = profile

    # --- профиль -------------------------------------------------------
    def get_profile(self, user_id: str) -> UserProfile | None:
        profile = self.store.profiles.get(user_id)
        return profile.model_copy(deep=True) if profile is not None else None

    def save_profile(self, profile: UserProfile) -> None:
        saved = profile.model_copy(deep=True)
        if not saved.updated_at:
            saved.updated_at = _now_iso()
        self.store.profiles[saved.user_id] = saved

    def calc_profile_preview(self, profile: UserProfile) -> ProfileCalculations:
        return nutrition_domain.calc_profile_preview(profile)

    # --- планы ---------------------------------------------------------
    def register_plan(self, plan: WeekPlan) -> None:
        """Сохранить план (например, из фикстуры) в хранилище."""
        self.store.plans[plan.plan_id] = plan.model_copy(deep=True)

    def generate_plan_options(self, user_id: str) -> list[WeekPlan]:
        profile = self.get_profile(user_id)
        if profile is None:
            raise ValueError(f"Профиль {user_id!r} не найден — сначала пройдите онбординг")
        diagnostics: dict[str, Any] = {}
        plans = planner_mod.generate_plan_options(
            profile, self.retrieval, self.llm, diagnostics=diagnostics
        )
        self.last_diagnostics = diagnostics
        for plan in plans:
            self.store.plans[plan.plan_id] = plan.model_copy(deep=True)
        self.store.plan_options[user_id] = [p.plan_id for p in plans]
        return plans

    def set_active_plan(self, user_id: str, plan_id: str) -> None:
        plan = self.store.plans.get(plan_id)
        if plan is None:
            raise ValueError(f"План {plan_id!r} не найден")
        if plan.user_id != user_id:
            raise ValueError("План принадлежит другому пользователю")
        self.store.active_plans[user_id] = plan_id
        self.store.plan_states.setdefault(plan_id, PlanState(plan_id=plan_id, user_id=user_id))

    def get_active_plan(self, user_id: str) -> WeekPlan | None:
        plan_id = self.store.active_plans.get(user_id)
        if not plan_id:
            return None
        plan = self.store.plans.get(plan_id)
        return plan.model_copy(deep=True) if plan is not None else None

    def update_plan(self, plan: WeekPlan) -> None:
        self.store.plans[plan.plan_id] = plan.model_copy(deep=True)

    def get_plan_state(self, user_id: str) -> PlanState | None:
        plan_id = self.store.active_plans.get(user_id)
        if not plan_id:
            return None
        state = self.store.plan_states.get(plan_id)
        if state is None:
            state = PlanState(plan_id=plan_id, user_id=user_id)
            self.store.plan_states[plan_id] = state
        return state

    def get_today_workout(self, user_id: str) -> WorkoutDay | None:
        plan = self.get_active_plan(user_id)
        if plan is None or not plan.days:
            return None
        days = sorted(plan.days, key=lambda d: d.day_index)
        done = sum(1 for log in self.store.logs if log.user_id == user_id and log.plan_id == plan.plan_id)
        return days[done % len(days)].model_copy(deep=True)

    def submit_workout(self, log: WorkoutLog) -> AdaptationResult:
        profile = self.get_profile(log.user_id)
        if profile is None:
            raise ValueError(f"Профиль {log.user_id!r} не найден")
        plan = self.store.plans.get(log.plan_id) or self.store.plans.get(
            self.store.active_plans.get(log.user_id, "")
        )
        if plan is None:
            raise ValueError(f"План {log.plan_id!r} не найден")
        log = log.model_copy(deep=True)
        if not log.date:
            log.date = _today_iso()
        state = self.store.plan_states.get(plan.plan_id)
        if state is None:
            state = PlanState(plan_id=plan.plan_id, user_id=log.user_id)
            self.store.plan_states[plan.plan_id] = state
        history = [x for x in self.store.logs if x.user_id == log.user_id]
        result = adaptation_mod.adapt(
            log,
            plan,
            state,
            profile,
            retrieval=self.retrieval,
            llm=self.llm,
            history=history,
        )
        self.store.plan_states[plan.plan_id] = state
        updated_plan = adaptation_mod.apply_changes_to_plan(plan, result.changes)
        for idx, day in enumerate(updated_plan.days):
            if day.day_index == result.next_day.day_index:
                updated_plan.days[idx] = result.next_day.model_copy(deep=True)
        self.store.plans[updated_plan.plan_id] = updated_plan
        self.store.logs.append(log)
        self.store.adaptations.setdefault(log.user_id, []).append(result)
        return result

    def get_history(self, user_id: str) -> list[WorkoutLog]:
        return [x.model_copy(deep=True) for x in self.store.logs if x.user_id == user_id]

    def get_last_adaptation(self, user_id: str) -> AdaptationResult | None:
        items = self.store.adaptations.get(user_id) or []
        return items[-1].model_copy(deep=True) if items else None

    # --- возврат после перерыва / пропуск ------------------------------
    def apply_return_protocol(self, user_id: str, days_gap: int = 0) -> tuple[WeekPlan | None, list[Change]]:
        plan = self.get_active_plan(user_id)
        if plan is None:
            return None, []
        new_plan, changes = adaptation_mod.apply_return_protocol(plan, days_gap=days_gap)
        self.update_plan(new_plan)
        return new_plan, changes

    def shift_missed_day(self, user_id: str) -> WeekPlan | None:
        plan = self.get_active_plan(user_id)
        if plan is None:
            return None
        today = self.get_today_workout(user_id)
        if today is None:
            return plan
        new_plan = adaptation_mod.shift_days_after_missed(plan, today.day_index)
        self.update_plan(new_plan)
        return new_plan

    def apply_return_protocol_to_plan(self, plan: WeekPlan, days_gap: int = 0) -> tuple[WeekPlan, list[Change]]:
        return adaptation_mod.apply_return_protocol(plan, days_gap=days_gap)

    # --- питание -------------------------------------------------------
    def generate_nutrition_plan(self, user_id: str) -> NutritionPlan:
        profile = self.get_profile(user_id)
        if profile is None:
            raise ValueError(f"Профиль {user_id!r} не найден")
        plan = nutrition_mod.build_nutrition_plan(profile, self.retrieval, self.llm)
        self.store.nutrition_plans[user_id] = plan
        return plan.model_copy(deep=True)

    def get_nutrition_plan(self, user_id: str) -> NutritionPlan | None:
        plan = self.store.nutrition_plans.get(user_id)
        return plan.model_copy(deep=True) if plan is not None else None

    def swap_meal(self, user_id: str, day_index: int, meal_index: int) -> NutritionPlan:
        profile = self.get_profile(user_id)
        if profile is None:
            raise ValueError(f"Профиль {user_id!r} не найден")
        plan = self.store.nutrition_plans.get(user_id) or nutrition_mod.build_nutrition_plan(
            profile, self.retrieval, self.llm
        )
        new_plan = nutrition_mod.swap_meal(
            plan, profile, day_index, meal_index, retrieval=self.retrieval, llm=self.llm
        )
        self.store.nutrition_plans[user_id] = new_plan
        return new_plan.model_copy(deep=True)

    # --- чат -----------------------------------------------------------
    def ask_agent(self, user_id: str, message: str) -> AgentReply:
        reply = orchestrator_mod.handle_message(self, user_id, message)
        history = self.store.chat_history.setdefault(user_id, [])
        history.append({"role": "user", "content": message})
        history.append(
            {
                "role": "assistant",
                "content": reply.text,
                "intent": reply.intent,
                "actions": reply.actions,
                "citations": [doc.model_dump(mode="json") for doc in reply.citations],
            }
        )
        return reply

    def clear_chat(self, user_id: str) -> None:
        self.store.chat_history[user_id] = []

    def get_chat_history(self, user_id: str) -> list[dict[str, Any]]:
        return [dict(x) for x in self.store.chat_history.get(user_id, [])]

    # --- прогресс ------------------------------------------------------
    def add_body_weight(self, user_id: str, weight_kg: float, date_str: str | None = None) -> None:
        entry = BodyWeightEntry(date=date_str or _today_iso(), weight_kg=float(weight_kg))
        entries = self.store.body_weights.setdefault(user_id, [])
        entries = [e for e in entries if e.date != entry.date]
        entries.append(entry)
        entries.sort(key=lambda e: e.date)
        self.store.body_weights[user_id] = entries

    def get_progress(self, user_id: str) -> ProgressSummary:
        weights = sorted(self.store.body_weights.get(user_id, []), key=lambda e: e.date)
        logs = [x for x in self.store.logs if x.user_id == user_id]

        weekly: dict[str, float] = {}
        readiness_sum: dict[str, float] = {}
        for log in logs:
            try:
                d = date.fromisoformat(str(log.date)[:10])
                week = f"{d.isocalendar().year}-W{d.isocalendar().week:02d}"
            except ValueError:
                week = "неизвестно"
            volume = 0.0
            for entry in log.entries:
                for st in entry.sets:
                    if st.done:
                        volume += (st.weight_kg or 0.0) * st.reps
            weekly[week] = weekly.get(week, 0.0) + volume
            for key in ("sleep_quality", "soreness", "energy", "stress"):
                readiness_sum[key] = readiness_sum.get(key, 0.0) + float(getattr(log.readiness, key))
        weekly_volume = [{"week": k, "volume_kg": round(v, 1)} for k, v in sorted(weekly.items())]
        readiness_avg = {k: round(v / len(logs), 2) for k, v in readiness_sum.items()} if logs else {}

        plan = self.get_active_plan(user_id)
        planned_per_week = plan.days_per_week if plan else 0
        weeks_count = len(weekly)
        planned_total = planned_per_week * weeks_count
        adherence = {
            "workouts_logged": len(logs),
            "planned_per_week": planned_per_week,
            "weeks": weeks_count,
            "planned_total": planned_total,
            "adherence": round(len(logs) / planned_total, 2) if planned_total else 0.0,
        }

        catalog = {e["id"]: e for e in load_exercises(self.root / "data" / "exercises.json")}
        best: dict[str, tuple[float, float, int]] = {}
        for log in logs:
            for entry in log.entries:
                for st in entry.sets:
                    if st.done and st.weight_kg and st.weight_kg > 0 and st.reps > 0:
                        val = adaptation_mod.e1rm(float(st.weight_kg), int(st.reps))
                        prev = best.get(entry.exercise_id)
                        if prev is None or val > prev[0]:
                            best[entry.exercise_id] = (val, float(st.weight_kg), int(st.reps))
        prs = [
            {
                "exercise_id": eid,
                "exercise_name": str((catalog.get(eid) or {}).get("name_ru") or eid),
                "e1rm": val,
                "weight_kg": w,
                "reps": r,
            }
            for eid, (val, w, r) in sorted(best.items(), key=lambda kv: (-kv[1][0], kv[0]))
        ][:10]

        parts = [f"Тренировок: {len(logs)}."]
        if weeks_count:
            parts.append(f"Недель с нагрузкой: {weeks_count}.")
        if planned_total:
            parts.append(f"Посещаемость: {int(round(100 * adherence['adherence']))}%.")
        if len(weights) >= 2:
            diff = weights[-1].weight_kg - weights[0].weight_kg
            parts.append(f"Вес тела: {weights[0].weight_kg:g} → {weights[-1].weight_kg:g} кг ({diff:+.1f}).")
        elif len(weights) == 1:
            parts.append(f"Вес тела: {weights[-1].weight_kg:g} кг.")
        if prs:
            top = prs[0]
            parts.append(f"Лучший e1RM: {top['exercise_name']} — {top['e1rm']} кг.")
        if not logs:
            parts.append("Пока нет данных о тренировках.")
        return ProgressSummary(
            weight_series=[BodyWeightEntry.model_validate(w.model_dump()) for w in weights],
            weekly_volume=weekly_volume,
            adherence=adherence,
            prs=prs,
            readiness_avg=readiness_avg,
            summary=" ".join(parts),
        )


_services: GymServices | None = None


def get_services() -> GymServices:
    global _services
    if _services is None:
        _services = GymServices()
    return _services


def reset_services(services: GymServices | None = None) -> None:
    global _services
    _services = services


# --- модульные обёртки фасада (контракт K-2) ---------------------------
def get_profile(user_id: str) -> UserProfile | None:
    return get_services().get_profile(user_id)


def save_profile(profile: UserProfile) -> None:
    get_services().save_profile(profile)


def calc_profile_preview(profile: UserProfile) -> ProfileCalculations:
    return get_services().calc_profile_preview(profile)


def generate_plan_options(user_id: str) -> list[WeekPlan]:
    return get_services().generate_plan_options(user_id)


def set_active_plan(user_id: str, plan_id: str) -> None:
    get_services().set_active_plan(user_id, plan_id)


def get_active_plan(user_id: str) -> WeekPlan | None:
    return get_services().get_active_plan(user_id)


def get_today_workout(user_id: str) -> WorkoutDay | None:
    return get_services().get_today_workout(user_id)


def submit_workout(log: WorkoutLog) -> AdaptationResult:
    return get_services().submit_workout(log)


def generate_nutrition_plan(user_id: str) -> NutritionPlan:
    return get_services().generate_nutrition_plan(user_id)


def swap_meal(user_id: str, day_index: int, meal_index: int) -> NutritionPlan:
    return get_services().swap_meal(user_id, day_index, meal_index)


def ask_agent(user_id: str, message: str) -> AgentReply:
    return get_services().ask_agent(user_id, message)


def get_history(user_id: str) -> list[WorkoutLog]:
    return get_services().get_history(user_id)


def get_progress(user_id: str) -> ProgressSummary:
    return get_services().get_progress(user_id)


def add_body_weight(user_id: str, weight_kg: float, date: str | None = None) -> None:
    get_services().add_body_weight(user_id, weight_kg, date)
