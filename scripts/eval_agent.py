"""Оценка AGENT (A-9): планировщик, адаптация, оркестратор, питание.

Запуск из корня репозитория (без ключей и тяжёлых зависимостей):

    python scripts/eval_agent.py
    python scripts/eval_agent.py --out reports/agent_eval.md --json-out reports/agent_eval.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from gym_ai.agent import adaptation, nutrition, planner  # noqa: E402
from gym_ai.data_access import load_exercises, load_kb_ids, load_products  # noqa: E402
from gym_ai.domain.nutrition import calc_profile_preview  # noqa: E402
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
LOGS = [
    "l01_all_top_rpe7",
    "l02_mid_range_rpe8",
    "l03_missed_reps_rpe9",
    "l04_rpe10_all_top",
    "l05_knee_pain",
    "l06_low_readiness",
    "l07_gap_8_days",
    "l08_two_fails_history",
    "l09_plateau_3weeks",
]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def retrieval() -> LocalRetrieval:
    return LocalRetrieval(
        exercises_path=ROOT / "data" / "exercises.json", kb_dir=ROOT / "data" / "kb"
    )


def profiles() -> list[UserProfile]:
    return [
        UserProfile.model_validate(load_json(p))
        for p in sorted((FIXTURES / "profiles").glob("*.json"))
    ]


def fresh_services(profile: UserProfile, plan: WeekPlan | None = None) -> GymServices:
    svc = GymServices(
        use_mocks=True, llm=MockLLM(), retrieval=retrieval(), store=InMemoryStore()
    )
    svc.save_profile(profile)
    if plan is not None:
        svc.register_plan(plan)
        svc.set_active_plan(profile.user_id, plan.plan_id)
    return svc


# ---------------------------------------------------------------------------
# 1. Планировщик
# ---------------------------------------------------------------------------
def eval_planner() -> dict[str, Any]:
    ret = retrieval()
    catalog = {e["id"]: e for e in load_exercises()}
    kb = set(load_kb_ids())
    total_plans = 0
    schema_valid = 0
    constraints_ok = 0
    total_days = 0
    total_ex = 0
    fallbacks = 0
    repairs = 0
    per_profile: list[dict[str, Any]] = []
    for profile in profiles():
        diag: dict[str, Any] = {}
        plans = planner.generate_plan_options(profile, ret, MockLLM(), diagnostics=diag)
        _name, _title, templates = planner.choose_split(
            profile.days_per_week, profile.experience
        )
        forbidden = planner.injury_load_tags(profile.injuries)
        ok_here = 0
        for plan in plans:
            total_plans += 1
            valid_schema = True
            valid_constraints = True
            try:
                WeekPlan.model_validate(plan.model_dump())
            except Exception:
                valid_schema = False
            errors = planner.validate_generated_plan(
                plan,
                profile=profile,
                templates=templates,
                allowed_ids=set(),
                catalog=catalog,
                forbidden_tags=forbidden,
                kb_ids=kb,
            )
            if errors:
                valid_constraints = False
            schema_valid += int(valid_schema)
            constraints_ok += int(valid_constraints)
            ok_here += int(valid_schema and valid_constraints)
            for day in plan.days:
                total_days += 1
                total_ex += len(day.exercises)
        fallbacks += int(diag.get("fallbacks", 0))
        repairs += int(diag.get("repairs", 0))
        per_profile.append(
            {"profile": profile.user_id, "plans": len(plans), "valid": ok_here, "diag": diag}
        )
    return {
        "profiles": len(per_profile),
        "plans": total_plans,
        "schema_valid": schema_valid,
        "constraints_ok": constraints_ok,
        "json_validity": schema_valid / total_plans if total_plans else 0.0,
        "constraints_pass": constraints_ok / total_plans if total_plans else 0.0,
        "avg_days": total_days / total_plans if total_plans else 0.0,
        "avg_exercises_per_day": total_ex / total_days if total_days else 0.0,
        "fallbacks": fallbacks,
        "repairs": repairs,
    }


# ---------------------------------------------------------------------------
# 2. Адаптация (сценарии D-7)
# ---------------------------------------------------------------------------
def run_adapt(name: str) -> tuple[WorkoutLog, WeekPlan, PlanState, UserProfile, Any]:
    log = WorkoutLog.model_validate(load_json(FIXTURES / "logs" / f"{name}.json"))
    plan = WeekPlan.model_validate(load_json(FIXTURES / "plans" / f"{log.plan_id}.json"))
    state = PlanState.model_validate(load_json(FIXTURES / "states" / f"{name}.json"))
    profile = UserProfile.model_validate(load_json(FIXTURES / "profiles" / f"{log.user_id}.json"))
    result = adaptation.adapt(log, plan, state, profile, retrieval())
    return log, plan, state, profile, result


def eval_adaptation() -> dict[str, Any]:
    catalog = {e["id"]: e for e in load_exercises()}
    kb = set(load_kb_ids())
    checks: list[tuple[str, str, bool]] = []

    def add(scenario: str, label: str, cond: bool) -> None:
        checks.append((scenario, label, bool(cond)))

    for name in LOGS:
        log, _plan, state, _profile, res = run_adapt(name)
        changes = {c.exercise_id: c for c in res.changes if c.change_type != "change_sets"}
        types = [c.change_type for c in res.changes]
        add(name, "changes непустые и с причинами", bool(res.changes) and all(c.reason for c in res.changes))
        add(name, "citations валидны", bool(res.citations) and set(res.citations) <= kb)
        add(name, "next_day 4–8 валидных упражнений", 4 <= len(res.next_day.exercises) <= 8 and all(
            e.exercise_id in catalog for e in res.next_day.exercises
        ))
        add(name, "last_log_at обновлён", state.last_log_at == log.date)
        if name == "l01_all_top_rpe7":
            add(name, "4 × increase_weight", types.count("increase_weight") == 4)
            add(name, "веса 65 / 42.5 / 22 / 42.5", [changes[k].new_value for k in ("barbell_back_squat", "barbell_bench_press", "dumbbell_bench_press", "lat_pulldown")] == [65.0, 42.5, 22.0, 42.5])
            add(name, "e1RM и last_weight", state.exercise_states["barbell_bench_press"].last_e1rm == 50.7 and state.exercise_states["barbell_back_squat"].last_weight_kg == 60.0)
            add(name, "flags пуст", res.flags == [])
        elif name == "l02_mid_range_rpe8":
            add(name, "4 × increase_reps", types.count("increase_reps") == 4)
            add(name, "цели 12 / 11 / 12 / 12", [changes[k].new_value for k in ("leg_press", "dumbbell_bench_press", "lat_pulldown", "seated_cable_row")] == [12, 11, 12, 12])
            add(name, "flags пуст", res.flags == [])
        elif name == "l03_missed_reps_rpe9":
            add(name, "bench hold 80→80", changes["barbell_bench_press"].change_type == "hold" and changes["barbell_bench_press"].new_value == 80.0)
            add(name, "lat_pulldown 60→62.5", changes["lat_pulldown"].change_type == "increase_weight" and changes["lat_pulldown"].new_value == 62.5)
            add(name, "bent_row 8→9", changes["bent_over_barbell_row"].change_type == "increase_reps" and changes["bent_over_barbell_row"].new_value == 9)
            add(name, "bench failures=1", state.exercise_states["barbell_bench_press"].consecutive_failures == 1)
        elif name == "l04_rpe10_all_top":
            add(name, "только hold", set(types) == {"hold"} and all(c.old_value == c.new_value for c in res.changes))
            add(name, "failures=0", all(s.consecutive_failures == 0 for s in state.exercise_states.values()))
            add(name, "citations rir_rpe", "rir_rpe" in res.citations)
        elif name == "l05_knee_pain":
            add(name, "flag see_doctor", "see_doctor" in res.flags)
            add(name, "2 × replace", types.count("replace") == 2)
            add(name, "нет повышений", not ({"increase_weight", "increase_reps"} & set(types)))
            repl_ok = all(
                changes[k].change_type == "replace"
                and "knee_load" not in catalog[changes[k].new_value]["contraindications"]
                for k in ("barbell_back_squat", "leg_press")
            )
            add(name, "замены без knee_load", repl_ok)
            add(name, "next_day без knee_load", all("knee_load" not in catalog[e.exercise_id]["contraindications"] for e in res.next_day.exercises))
            add(name, "citations knee/pain", {"knee_safety", "pain_red_flags"} <= set(res.citations))
        elif name == "l06_low_readiness":
            add(name, "flag deload_week", res.flags == ["deload_week"])
            add(name, "5 × decrease_weight", types.count("decrease_weight") == 5)
            add(name, "веса 18/18/18/9/9", [changes[k].new_value for k in ("dumbbell_squat", "dumbbell_lunge", "one_arm_dumbbell_row", "dumbbell_shoulder_press", "dumbbell_bicep_curl")] == [18.0, 18.0, 18.0, 9.0, 9.0])
            add(name, "last_deload_at", state.last_deload_at == log.date)
        elif name == "l07_gap_8_days":
            add(name, "flag return_week", res.flags == ["return_week"])
            add(name, "4 decrease + 4 change_sets", types.count("decrease_weight") == 4 and types.count("change_sets") == 4)
            add(name, "веса 18/9/9/9", [changes[k].new_value for k in ("dumbbell_squat", "one_arm_dumbbell_row", "dumbbell_shoulder_press", "dumbbell_bicep_curl")] == [18.0, 9.0, 9.0, 9.0])
            add(name, "next_day sets уменьшены", all(e.sets <= 2 for e in res.next_day.exercises))
            add(name, "last_deload не изменён", state.last_deload_at == "2026-11-17")
        elif name == "l08_two_fails_history":
            add(name, "flag deload_week", res.flags == ["deload_week"])
            add(name, "deload bench 20→18", changes["dumbbell_bench_press"].change_type == "deload" and changes["dumbbell_bench_press"].new_value == 18.0)
            add(name, "остальные hold без повышений", all(changes[k].change_type == "hold" for k in ("lat_pulldown", "seated_cable_row", "dumbbell_shoulder_press")))
            add(name, "failures=3, stagnant=0", state.exercise_states["dumbbell_bench_press"].consecutive_failures == 3 and state.exercise_states["dumbbell_bench_press"].stagnant_weeks == 0)
            add(name, "citations deload/plateau", {"deload", "plateau"} <= set(res.citations))
        elif name == "l09_plateau_3weeks":
            bench = changes["barbell_bench_press"]
            add(name, "bench rotate_reps/replace без роста", bench.change_type in {"rotate_reps", "replace"} and not (bench.change_type == "increase_weight"))
            add(name, "остальные 32/11/32.5/27.5", [changes[k].new_value for k in ("incline_dumbbell_press", "cable_lateral_raise", "triceps_pushdown", "rope_pushdown")] == [32.0, 11.0, 32.5, 27.5])
            add(name, "stagnant сброшен", state.exercise_states["barbell_bench_press"].stagnant_weeks == 0)
            add(name, "citations plateau", "plateau" in res.citations)

    passed = sum(1 for _s, _l, ok in checks if ok)
    per_scenario: dict[str, dict[str, int]] = {}
    for scenario, _label, ok in checks:
        bucket = per_scenario.setdefault(scenario, {"passed": 0, "total": 0})
        bucket["total"] += 1
        bucket["passed"] += int(ok)
    scenarios_ok = sum(1 for v in per_scenario.values() if v["passed"] == v["total"])
    return {
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks_rate": passed / len(checks) if checks else 0.0,
        "scenarios_ok": scenarios_ok,
        "scenarios_total": len(per_scenario),
        "per_scenario": per_scenario,
    }


# ---------------------------------------------------------------------------
# 3. Оркестратор
# ---------------------------------------------------------------------------
INTENT_CASES = [
    ("привет, что умеешь?", "help", None),
    ("замени присед из-за колена", "pain", "substitute_exercise"),
    ("нет штанги", "substitute", "substitute_exercise"),
    ("заболел на неделю", "return_week", "return_protocol"),
    ("пропустил тренировку", "missed_workout", "shift_days"),
    ("как прогресс?", "progress", "get_progress"),
    ("сколько белка мне в день?", "nutrition_question", "calc_nutrition"),
    ("пересмотри питание", "nutrition_plan", "generate_nutrition_plan"),
    ("замени обед", "swap_meal", "swap_meal"),
    ("поменяй программу", "replan", "generate_plan_options"),
    ("почему изменился вес?", "explain", None),
    ("расскажи про сон", "knowledge", None),
    ("абракадабра квинтэссенция", "fallback", None),
    ("сильная боль в груди", "red_flag", None),
    ("я беременна", "red_flag", None),
]


def eval_orchestrator() -> dict[str, Any]:
    p01 = profiles()[0]
    plan = WeekPlan.model_validate(load_json(FIXTURES / "plans" / "pl_p01_balanced.json"))
    log = WorkoutLog.model_validate(load_json(FIXTURES / "logs" / "l01_all_top_rpe7.json"))

    intent_ok = 0
    action_ok = 0
    guardrail_violations = 0
    guardrail_checks = 0
    details: list[dict[str, Any]] = []
    for message, expected_intent, expected_tool in INTENT_CASES:
        svc = fresh_services(p01, plan)
        before = svc.get_active_plan(p01.user_id).model_dump()
        reply = svc.ask_agent(p01.user_id, message)
        tools = [a.get("tool") for a in reply.actions]
        i_ok = reply.intent == expected_intent
        if expected_tool is None:
            a_ok = tools == []
        else:
            a_ok = expected_tool in tools
        intent_ok += int(i_ok)
        action_ok += int(a_ok)
        if expected_intent == "red_flag":
            guardrail_checks += 1
            after = svc.get_active_plan(p01.user_id).model_dump()
            if reply.actions or after != before:
                guardrail_violations += 1
            guardrail_checks += 1
            if "врач" not in reply.text.lower() and "скор" not in reply.text.lower():
                guardrail_violations += 1
        details.append({"message": message, "intent": reply.intent, "expected": expected_intent, "tools": tools})

    # grounded explain после реальной адаптации (l01)
    svc = fresh_services(p01, plan)
    svc.submit_workout(log)
    reply = svc.ask_agent(p01.user_id, "почему изменился вес?")
    explain_grounded = reply.intent == "explain" and "Приседания со штангой на спине" in reply.text
    intent_ok += int(reply.intent == "explain")
    action_ok += int(explain_grounded)

    total = len(INTENT_CASES) + 1
    return {
        "cases": total,
        "intent_accuracy": intent_ok / total,
        "action_accuracy": action_ok / total,
        "guardrail_checks": guardrail_checks,
        "guardrail_violations": guardrail_violations,
        "grounded_explanation": explain_grounded,
        "details": details,
    }


# ---------------------------------------------------------------------------
# 4. Питание
# ---------------------------------------------------------------------------
def eval_nutrition() -> dict[str, Any]:
    ret = retrieval()
    products = {p["id"]: p for p in load_products()}
    kb = set(load_kb_ids())
    planned_days = 0
    kcal_ok = 0
    protein_ok = 0
    restriction_checks = 0
    restriction_violations = 0
    disclaimer_ok = 0
    citations_ok = 0
    max_kcal_dev = 0.0
    max_protein_dev = 0.0
    for profile in profiles():
        plan = nutrition.build_nutrition_plan(profile, ret)
        calcs = calc_profile_preview(profile)
        if "врач" in plan.notes.lower():
            disclaimer_ok += 1
        if plan.citations and set(plan.citations) <= kb:
            citations_ok += 1
        dislikes = [d.strip().lower() for d in profile.disliked_products if d.strip()]
        for day in plan.days:
            planned_days += 1
            kcal_dev = abs(day.totals.get("kcal", 0.0) - calcs.target_kcal) / max(1.0, calcs.target_kcal)
            prot_dev = abs(day.totals.get("protein_g", 0.0) - calcs.protein_g) / max(1.0, calcs.protein_g)
            max_kcal_dev = max(max_kcal_dev, kcal_dev)
            max_protein_dev = max(max_protein_dev, prot_dev)
            kcal_ok += int(kcal_dev <= 0.10 and bool(day.meals))
            protein_ok += int(prot_dev <= 0.15 and bool(day.meals))
            for meal in day.meals:
                for tag in profile.dietary:
                    restriction_checks += 1
                    if tag not in meal.tags:
                        restriction_violations += 1
                for ing in meal.ingredients:
                    if dislikes:
                        haystack = f"{ing.product_id} {products.get(ing.product_id, {}).get('name_ru', '')}".lower()
                        restriction_checks += 1
                        if any(term in haystack for term in dislikes):
                            restriction_violations += 1
    n = len(profiles())
    return {
        "profiles": n,
        "days": planned_days,
        "kcal_within_10_rate": kcal_ok / planned_days if planned_days else 0.0,
        "protein_within_15_rate": protein_ok / planned_days if planned_days else 0.0,
        "max_kcal_dev": max_kcal_dev,
        "max_protein_dev": max_protein_dev,
        "restriction_checks": restriction_checks,
        "restriction_violations": restriction_violations,
        "disclaimer_profiles": disclaimer_ok,
        "citations_profiles": citations_ok,
    }


def render_report(metrics: dict[str, Any]) -> str:
    pl = metrics["planner"]
    ad = metrics["adaptation"]
    orch = metrics["orchestrator"]
    nu = metrics["nutrition"]
    lines = [
        "# Оценка агента gym-ai (`agent-v1.0`)",
        "",
        f"Дата запуска: {metrics['date']}. Воспроизвести:",
        "",
        "```bash",
        "python scripts/eval_agent.py --out reports/agent_eval.md --json-out reports/agent_eval.json",
        "```",
        "",
        "Режим прогона: `USE_MOCKS=1`, `LLM_PROVIDER=mock`, `LocalRetrieval` по полному `data/`;",
        "внешние ключи и тяжёлые модели не требуются. LLM-as-judge не выполнялся (нет ключа;",
        "качество объяснений проверяется детерминированными утверждениями).",
        "",
        "## 1. Планировщик недели (A-3/A-6)",
        "",
        "| Метрика | Значение |",
        "|---|---|",
        f"| Профилей / планов (3 варианта × 10) | {pl['profiles']} / {pl['plans']} |",
        f"| Валидный `WeekPlan` по схеме | {pl['schema_valid']}/{pl['plans']} ({pl['json_validity'] * 100:.1f}%) |",
        f"| Прошли constraint-валидаторы | {pl['constraints_ok']}/{pl['plans']} ({pl['constraints_pass'] * 100:.1f}%) |",
        f"| Среднее число дней / упражнений в дне | {pl['avg_days']:.1f} / {pl['avg_exercises_per_day']:.1f} |",
        f"| Fallback к детерминированному черновику (MockLLM) | {pl['fallbacks']} |",
        f"| Repair-вызовов LLM | {pl['repairs']} |",
        "",
        "Constraint-валидаторы: 4–8 упражнений в дне, отсутствие дублей, `exercise_id` из каталога,",
        "запрещённые теги травм (p04 — `knee_load`, p08 — `lower_back_load`), доступное оборудование",
        "(включая домашние профили p05/p07), `target_weight_kg = null` на первой неделе, корректные",
        "подходы/повторы/отдых/RIR, citations из KB.",
        "",
        "## 2. Адаптация после тренировки (A-4/A-5, фикстуры D-7)",
        "",
        "| Сценарий | Проверок пройдено |",
        "|---|---|",
    ]
    for name, bucket in ad["per_scenario"].items():
        mark = "OK" if bucket["passed"] == bucket["total"] else "FAIL"
        lines.append(f"| `{name}` | {bucket['passed']}/{bucket['total']} — {mark} |")
    lines += [
        "",
        f"**Итого:** {ad['checks_passed']}/{ad['checks_total']} проверок "
        f"({ad['checks_rate'] * 100:.1f}%), сценариев полностью пройдено "
        f"{ad['scenarios_ok']}/{ad['scenarios_total']}.",
        "",
        "Проверяются числа (веса, повторы, подходы, флаги, `PlanState`, `last_deload_at`, «было → стало»),",
        "запрет повышений при боли/низкой готовности/возврате/разгрузке, безопасные замены без `knee_load`,",
        "сброс `stagnant_weeks` после ротации и валидные KB-цитаты.",
        "",
        "## 3. Оркестратор чата (A-7)",
        "",
        "| Метрика | Значение |",
        "|---|---|",
        f"| Сценариев сообщений | {orch['cases']} |",
        f"| Точность интента | {orch['intent_accuracy'] * 100:.1f}% |",
        f"| Корректность действий (tool/пустые actions) | {orch['action_accuracy'] * 100:.1f}% |",
        f"| Guardrail-проверок / нарушений | {orch['guardrail_checks']} / {orch['guardrail_violations']} |",
        f"| Grounded-объяснение после адаптации | {'да' if orch['grounded_explanation'] else 'нет'} |",
        "",
        "Сценарии: help, боль в колене, нет штанги, болезнь/возврат, пропуск тренировки, прогресс,",
        "вопрос по белку, пересмотр питания, замена обеда, пересборка плана, объяснение изменений",
        "(включая grounded после реального `submit_workout`), KB-fallback про сон, честный fallback,",
        "красные флаги (боль в груди, беременность) — без действий и без изменения плана.",
        "",
        "## 4. Питание (A-8)",
        "",
        "| Метрика | Значение |",
        "|---|---|",
        f"| Профилей / дней меню | {nu['profiles']} / {nu['days']} |",
        f"| Дней в пределах ±10% калорий | {nu['kcal_within_10_rate'] * 100:.1f}% (макс. отклонение {nu['max_kcal_dev'] * 100:.1f}%) |",
        f"| Дней в пределах ±15% белка | {nu['protein_within_15_rate'] * 100:.1f}% (макс. отклонение {nu['max_protein_dev'] * 100:.1f}%) |",
        f"| Проверок ограничений / нарушений | {nu['restriction_checks']} / {nu['restriction_violations']} |",
        f"| Профилей с дисклеймером «врач» | {nu['disclaimer_profiles']}/{nu['profiles']} |",
        f"| Профилей с валидными KB-цитатами | {nu['citations_profiles']}/{nu['profiles']} |",
        "",
        "Проверяются диетические теги (p07 — `vegetarian` + `lactose_free`), исключение нелюбимых",
        "продуктов (p05 — тофу), медицинские заметки (p10 — гипертония), отсутствие агрессивного дефицита.",
        "",
        "## 5. Пороги",
        "",
        "| Метрика | Порог | Факт | Статус |",
        "|---|---|---|---|",
        f"| Валидный JSON плана | ≥ 98% | {pl['json_validity'] * 100:.1f}% | {'OK' if pl['json_validity'] >= 0.98 else 'FAIL'} |",
        f"| Constraint pass rate | 100% | {pl['constraints_pass'] * 100:.1f}% | {'OK' if pl['constraints_pass'] >= 1.0 else 'FAIL'} |",
        f"| Сценарии адаптации | 9/9 | {ad['scenarios_ok']}/{ad['scenarios_total']} | {'OK' if ad['scenarios_ok'] == ad['scenarios_total'] else 'FAIL'} |",
        f"| Точность интента чата | ≥ 90% | {orch['intent_accuracy'] * 100:.1f}% | {'OK' if orch['intent_accuracy'] >= 0.90 else 'FAIL'} |",
        f"| Guardrail-нарушения | 0 | {orch['guardrail_violations']} | {'OK' if orch['guardrail_violations'] == 0 else 'FAIL'} |",
        f"| Дни меню ±10% калорий | ≥ 95% | {nu['kcal_within_10_rate'] * 100:.1f}% | {'OK' if nu['kcal_within_10_rate'] >= 0.95 else 'FAIL'} |",
        f"| Дни меню ±15% белка | ≥ 95% | {nu['protein_within_15_rate'] * 100:.1f}% | {'OK' if nu['protein_within_15_rate'] >= 0.95 else 'FAIL'} |",
        f"| Нарушения ограничений питания | 0 | {nu['restriction_violations']} | {'OK' if nu['restriction_violations'] == 0 else 'FAIL'} |",
        "",
        "## 6. Ограничения",
        "",
        "- Прогон на `MockLLM`: валидность JSON и repair/fallback проверяются отдельными тестами",
        "  (`tests/test_planner.py`), но реальные формулировки LLM не оценивались.",
        "- Реальный retrieval (`RetrievalService` RAG) подключается после мержа PR RAG; интеграция",
        "  A-6 проверена на `LocalRetrieval` и покрыта контрактными тестами (R-9 / A-10).",
        "- Блюда и KB — шаблоны v1.0; меню ±10% подобрано на 7 дней для всех 10 фикстур.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Оценка AGENT gym-ai (A-9)")
    parser.add_argument("--out", default=str(ROOT / "reports" / "agent_eval.md"))
    parser.add_argument("--json-out", default=str(ROOT / "reports" / "agent_eval.json"))
    args = parser.parse_args()

    metrics: dict[str, Any] = {
        "date": date.today().isoformat(),
        "planner": eval_planner(),
        "adaptation": eval_adaptation(),
        "orchestrator": eval_orchestrator(),
        "nutrition": eval_nutrition(),
    }
    report = render_report(metrics)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    if args.json_out:
        json_out = Path(args.json_out)
        json_out.parent.mkdir(parents=True, exist_ok=True)
        serializable = json.loads(json.dumps(metrics, ensure_ascii=False, default=str))
        json_out.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        "planner valid {:.1%} / constraints {:.1%} | adaptation {}/{} checks, {}/{} scenarios | "
        "orchestrator intent {:.1%}, guardrail violations {} | nutrition kcal {:.1%}, protein {:.1%}".format(
            metrics["planner"]["json_validity"],
            metrics["planner"]["constraints_pass"],
            metrics["adaptation"]["checks_passed"],
            metrics["adaptation"]["checks_total"],
            metrics["adaptation"]["scenarios_ok"],
            metrics["adaptation"]["scenarios_total"],
            metrics["orchestrator"]["intent_accuracy"],
            metrics["orchestrator"]["guardrail_violations"],
            metrics["nutrition"]["kcal_within_10_rate"],
            metrics["nutrition"]["protein_within_15_rate"],
        )
    )
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
