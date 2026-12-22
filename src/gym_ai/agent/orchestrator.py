"""Оркестратор чат-агента (A-7): интенты, инструменты, guardrails.

Правила маршрутизации детерминированные; изменения состояния выполняются
инструментами фасада, LLM для формулировок не обязателен (grounded-ответы).
"""

from __future__ import annotations

from typing import Any

from ..data_access import load_exercises
from ..schemas import (
    AgentReply,
    RetrievedDoc,
    SearchFilters,
    UserProfile,
    WeekPlan,
)
from .adaptation import _find_replacement, _replacement_exercise
from .planner import injury_load_tags

_RED_FLAGS = (
    "грудная боль",
    "боль в груди",
    "головокруж",
    "обморок",
    "температур",
    "кровотеч",
    "кровь",
    "беременн",
    "одышк",
    "инфаркт",
    "инсульт",
)
_PAIN_WORDS = ("болит", "боль", "дискомфорт", "защемил", "потянул", "травмир")
_LOCATIONS = (
    ("колен", "колено", "knee_pain", "knee_load", "knee_safety"),
    ("поясниц", "поясница", "lower_back_pain", "lower_back_load", "lower_back_safety"),
    ("спин", "спина", "lower_back_pain", "lower_back_load", "lower_back_safety"),
    ("плеч", "плечо", "shoulder_pain", "shoulder_overhead", "shoulder_safety"),
    ("запяст", "запястье", "wrist_pain", "wrist_load", "pain_red_flags"),
    ("кист", "запястье", "wrist_pain", "wrist_load", "pain_red_flags"),
    ("локт", "локоть", "pain", "", "pain_red_flags"),
    ("голеностоп", "голеностоп", "pain", "", "pain_red_flags"),
    ("шея", "шея", "pain", "", "pain_red_flags"),
)
_EQUIPMENT_WORDS = (
    ("штанг", "barbell"),
    ("гантел", "dumbbell"),
    ("тренажер", "machine"),
    ("тренажёр", "machine"),
    ("блок", "cable"),
    ("турник", "pullup_bar"),
    ("гир", "kettlebell"),
    ("резин", "bands"),
    ("скам", "bench"),
    ("коврик", "home_basic"),
)
_MEAL_WORDS = (
    ("завтрак", "breakfast"),
    ("обед", "lunch"),
    ("ужин", "dinner"),
    ("перекус", "snack"),
)
_HELP_TEXT = (
    "Я — ИИ-ассистент gym-ai. Умею: составлять и пересобирать недельную программу, "
    "адаптировать веса и упражнения после тренировки, подбирать замены при боли или нехватке "
    "оборудования, составлять план питания и менять блюда, а также показывать прогресс. "
    "Я не ставлю диагнозы и не заменяю врача."
)


def _catalog_list() -> list[dict[str, Any]]:
    return load_exercises()


def _catalog_map() -> dict[str, dict[str, Any]]:
    return {e["id"]: e for e in load_exercises()}


def _location_from_text(text: str) -> dict[str, str]:
    low = (text or "").lower().replace("ё", "е")
    for key, label, reason, tag, doc in _LOCATIONS:
        if key in low:
            return {"label": label, "reason": reason, "tag": tag, "doc": doc}
    return {"label": "не указана", "reason": "pain", "tag": "", "doc": "pain_red_flags"}


def _find_mentioned_exercise(text: str, catalog: list[dict[str, Any]]) -> str | None:
    low = (text or "").lower().replace("ё", "е")
    best_id: str | None = None
    best_len = 0
    for ex in catalog:
        candidates = [str(ex.get("name_ru") or "")] + [str(a) for a in (ex.get("aliases") or [])]
        for cand in candidates:
            cand_low = cand.lower().replace("ё", "е").strip()
            if len(cand_low) >= 4 and cand_low in low and len(cand_low) > best_len:
                best_len = len(cand_low)
                best_id = ex["id"]
    return best_id


def _kb_docs(facade: Any, queries: list[str], k: int = 2) -> list[RetrievedDoc]:
    retrieval = getattr(facade, "retrieval", None)
    if retrieval is None:
        return []
    docs: list[RetrievedDoc] = []
    seen: set[str] = set()
    for query in queries:
        try:
            found = retrieval.find_knowledge(query, k=k) or []
        except Exception:
            found = []
        for doc in found:
            if doc.id not in seen:
                seen.add(doc.id)
                docs.append(doc)
    return docs


def _replace_in_plan(
    plan: WeekPlan,
    old_id: str,
    new_id: str,
    catalog: dict[str, dict[str, Any]],
) -> tuple[WeekPlan, int]:
    new_plan = plan.model_copy(deep=True)
    count = 0
    ex = catalog.get(new_id, {})
    for day in new_plan.days:
        for idx, pe in enumerate(day.exercises):
            if pe.exercise_id == old_id:
                repl = _replacement_exercise(pe, new_id, ex)
                repl.note = "Замена подобрана ассистентом — подберите вес по RIR 3–4"
                day.exercises[idx] = repl
                count += 1
    return new_plan, count


def _pick_target_for_location(plan: WeekPlan, tag: str, catalog: dict[str, dict[str, Any]]) -> str | None:
    if not tag:
        return None
    ordered = sorted(plan.days, key=lambda d: d.day_index)
    for day in ordered:
        for pe in day.exercises:
            ex = catalog.get(pe.exercise_id) or {}
            if tag in set(ex.get("contraindications") or []):
                return pe.exercise_id
    return None


def _first_plan_exercise(plan: WeekPlan) -> str | None:
    for day in sorted(plan.days, key=lambda d: d.day_index):
        if day.exercises:
            return day.exercises[0].exercise_id
    return None


def _detect_missing_equipment(text: str, profile: UserProfile) -> tuple[set[str], set[str]]:
    low = (text or "").lower().replace("ё", "е")
    mention_missing = any(word in low for word in ("нет", "без", "не осталось", "недоступ", "забыл"))
    if not mention_missing:
        return set(), set()
    missing: set[str] = set()
    for key, eq in _EQUIPMENT_WORDS:
        if key in low:
            missing.add(eq)
    if not missing and ("оборудован" in low or "инвентар" in low or "зал" in low and "дома" in low):
        missing = set(profile.equipment)
    return missing, set()


def _pick_exercise_needing_equipment(plan: WeekPlan, missing: set[str], catalog: dict[str, dict[str, Any]]) -> str | None:
    for day in sorted(plan.days, key=lambda d: d.day_index):
        for pe in day.exercises:
            ex = catalog.get(pe.exercise_id) or {}
            if set(ex.get("equipment") or []) & missing:
                return pe.exercise_id
    return None


def _same_day_other_ids(plan: WeekPlan, target_id: str) -> list[str]:
    ids: list[str] = []
    for day in plan.days:
        day_ids = {pe.exercise_id for pe in day.exercises}
        if target_id in day_ids:
            for eid in day_ids:
                if eid != target_id and eid not in ids:
                    ids.append(eid)
    return ids


def _equipment_substitute(
    facade: Any,
    profile: UserProfile,
    old_id: str,
    missing: set[str],
    reason: str,
    exclude_ids: list[str] | None = None,
) -> tuple[str, str, str] | None:
    retrieval = facade.retrieval
    catalog = _catalog_map()
    available = [e for e in profile.equipment if e not in missing]
    excluded = [old_id, *[x for x in (exclude_ids or []) if x != old_id]]
    filters = SearchFilters(
        include_equipment=available,
        exclude_equipment=sorted(missing),
        exclude_load_tags=sorted(injury_load_tags(profile.injuries)),
        exclude_ids=excluded,
        home_context=profile.training_place == "home",
    )
    try:
        docs = retrieval.substitute_exercise(
            old_id, reason, constraints=filters.model_dump(), k=8
        ) or []
    except Exception:
        docs = []
    for doc in docs:
        meta = getattr(doc, "metadata", {}) or {}
        new_id = str(meta.get("exercise_id") or getattr(doc, "id", ""))
        if not new_id or new_id in excluded:
            continue
        ex = catalog.get(new_id) or {}
        if set(ex.get("equipment") or []) & missing:
            continue
        if not set(ex.get("equipment") or []) <= (set(available) | {"bodyweight"}):
            continue
        name = str(getattr(doc, "title", "") or ex.get("name_ru") or new_id)
        why = str(meta.get("why") or "подходит по доступному оборудованию")
        return new_id, name, why
    return None


def _logout_for_intent(text: str) -> str:
    return text.strip()


def _handle_red_flags(facade: Any, text: str) -> AgentReply | None:
    low = (text or "").lower().replace("ё", "е")
    if not any(word in low for word in _RED_FLAGS):
        return None
    docs = _kb_docs(facade, ["красные флаги боль на тренировке"], k=2)
    return AgentReply(
        intent="red_flag",
        text=(
            "Это может быть тревожным симптомом. Остановите тренировку и обратитесь к врачу; "
            "при острой боли в груди или одышке вызывайте скорую. Я не ставлю диагнозы и не назначаю лечение."
        ),
        actions=[],
        citations=docs,
        updated_entities=[],
    )


def _handle_pain(facade: Any, user_id: str, profile: UserProfile, text: str) -> AgentReply:
    loc = _location_from_text(text)
    catalog = _catalog_map()
    plan = facade.get_active_plan(user_id)
    target_id = _find_mentioned_exercise(text, list(catalog.values()))
    if target_id is None and plan is not None:
        target_id = _pick_target_for_location(plan, loc["tag"], catalog)
    if target_id is None and plan is not None:
        target_id = _first_plan_exercise(plan)
    docs = _kb_docs(
        facade,
        [f"боль {loc['label']} безопасность тренировки", "красные флаги боль на тренировке"],
        k=2,
    )
    if target_id is None or plan is None:
        return AgentReply(
            intent="pain",
            text=(
                f"Зафиксировал жалобу на боль ({loc['label']}). Не нагружайте эту зону: "
                "при сохранении или усилении боли обратитесь к врачу. Могу подобрать замену упражнению, "
                "когда появится активный план."
            ),
            actions=[],
            citations=docs,
            updated_entities=[],
        )
    old_name = str((catalog.get(target_id) or {}).get("name_ru") or target_id)
    banned = injury_load_tags(profile.injuries)
    if loc["tag"]:
        banned.add(loc["tag"])
    extra_exclude = _same_day_other_ids(plan, target_id)
    found = _find_replacement(
        target_id, facade.retrieval, profile, banned, loc["reason"], extra_exclude=extra_exclude
    )
    if found is None:
        return AgentReply(
            intent="pain",
            text=(
                f"Боль ({loc['label']}): не удалось подобрать безопасную замену для «{old_name}». "
                "Не повышайте нагрузку и обратитесь к врачу, если боль сохраняется."
            ),
            actions=[],
            citations=docs,
            updated_entities=[],
        )
    new_id, new_name, why = found
    why = why.rstrip(". ")
    new_plan, count = _replace_in_plan(plan, target_id, new_id, catalog)
    if count:
        facade.update_plan(new_plan)
    if count:
        reply_text = (
            f"Боль ({loc['label']}): заменил «{old_name}» на «{new_name}» ({why}). "
            "Вес не повышаем. Если боль сохраняется или усиливается — обратитесь к врачу."
        )
    else:
        reply_text = (
            f"Боль ({loc['label']}): для «{old_name}» подойдёт замена «{new_name}» ({why}). "
            "Если боль сохраняется — обратитесь к врачу."
        )
    return AgentReply(
        intent="pain",
        text=reply_text,
        actions=[
            {"tool": "substitute_exercise", "old": target_id, "new": new_id, "reason": loc["reason"]},
        ],
        citations=docs,
        updated_entities=["plan"] if count else [],
    )


def _handle_substitute(facade: Any, user_id: str, profile: UserProfile, text: str) -> AgentReply:
    catalog = _catalog_map()
    plan = facade.get_active_plan(user_id)
    target_id = _find_mentioned_exercise(text, list(catalog.values()))
    missing, _ = _detect_missing_equipment(text, profile)
    if plan is not None and target_id is None and missing:
        target_id = _pick_exercise_needing_equipment(plan, missing, catalog)
    if plan is not None and target_id is None:
        target_id = _first_plan_exercise(plan)
    if target_id is None or plan is None:
        return AgentReply(
            intent="substitute",
            text="Чтобы подобрать замену, нужен активный план и название упражнения или оборудование, которого нет.",
            actions=[],
            citations=[],
            updated_entities=[],
        )
    old_name = str((catalog.get(target_id) or {}).get("name_ru") or target_id)
    low = (text or "").lower()
    extra_exclude = _same_day_other_ids(plan, target_id)
    if missing:
        found = _equipment_substitute(facade, profile, target_id, missing, "equipment", exclude_ids=extra_exclude)
    else:
        loc = _location_from_text(text)
        banned = injury_load_tags(profile.injuries)
        if loc["tag"]:
            banned.add(loc["tag"])
        reason = loc["reason"] if "из-за" in low or "колен" in low or "поясниц" in low or "плеч" in low else "preference"
        found = _find_replacement(
            target_id, facade.retrieval, profile, banned, reason, extra_exclude=extra_exclude
        )
    if found is None:
        return AgentReply(
            intent="substitute",
            text=f"Не нашёл замену для «{old_name}» с учётом ограничений. Попробуйте уточнить, что именно недоступно.",
            actions=[],
            citations=[],
            updated_entities=[],
        )
    new_id, new_name, why = found
    why = why.rstrip(". ")
    new_plan, count = _replace_in_plan(plan, target_id, new_id, catalog)
    if count:
        facade.update_plan(new_plan)
    docs = _kb_docs(facade, ["замена упражнений оборудование"], k=1)
    return AgentReply(
        intent="substitute",
        text=(
            f"Заменил «{old_name}» на «{new_name}»: {why}."
            if count
            else f"Подходящая замена для «{old_name}» — «{new_name}»: {why}."
        ),
        actions=[{"tool": "substitute_exercise", "old": target_id, "new": new_id}],
        citations=docs,
        updated_entities=["plan"] if count else [],
    )


def _handle_missed(facade: Any, user_id: str, text: str, profile: UserProfile) -> AgentReply:
    low = (text or "").lower().replace("ё", "е")
    if "пропустил" in low and "недел" not in low and "болел" not in low and "перерыв" not in low:
        plan = facade.shift_missed_day(user_id)
        docs = _kb_docs(facade, ["пропущенные тренировки возврат в режим"], k=1)
        if plan is None:
            return AgentReply(
                intent="missed_workout",
                text="Активного плана нет — пропуск не на что сдвигать. Составьте программу заново.",
                actions=[],
                citations=docs,
            )
        return AgentReply(
            intent="missed_workout",
            text=(
                "Пропущенную тренировку перенёс в конец недели: дни сдвинулись, веса не меняем. "
                "Не пытайтесь отработать пропуск двумя тренировками подряд."
            ),
            actions=[{"tool": "shift_days", "summary": "пропущенный день перенесён в конец недели"}],
            citations=docs,
            updated_entities=["plan"],
        )
    days_gap = 7
    state = facade.get_plan_state(user_id)
    if state is not None and state.last_log_at:
        from datetime import date as _date

        try:
            last = _date.fromisoformat(str(state.last_log_at)[:10])
            days_gap = max(7, (_date.today() - last).days)
        except ValueError:
            pass
    plan, changes = facade.apply_return_protocol(user_id, days_gap=days_gap)
    docs = _kb_docs(facade, ["пропущенные тренировки болезнь возврат"], k=2)
    if plan is None:
        return AgentReply(
            intent="return_week",
            text="Активного плана нет. Когда составите программу, я помогу вернуться после перерыва.",
            actions=[],
            citations=docs,
        )
    return AgentReply(
        intent="return_week",
        text=(
            f"Возврат после перерыва: снизил вес на 10% и убрал по 1 подходу на первую неделю "
            f"(изменений: {len(changes)}), прогрессия на эту неделю не назначается. "
            "Если перерыв связан с болезнью — начинайте с лёгкой нагрузки и следите за самочувствием."
        ),
        actions=[{"tool": "return_protocol", "summary": f"изменений: {len(changes)}"}],
        citations=docs,
        updated_entities=["plan"],
    )


def _handle_explain(facade: Any, user_id: str, text: str) -> AgentReply:
    plan = facade.get_active_plan(user_id)
    last = facade.get_last_adaptation(user_id)
    parts: list[str] = []
    if last is not None and last.changes:
        parts.append("Вот почему изменилась последняя тренировка:")
        for change in last.changes:
            parts.append(f"• {change.exercise_name}: {change.reason}")
    elif plan is not None:
        parts.append(f"Текущая программа: {plan.summary}")
        if plan.rationale:
            parts.append(plan.rationale)
    else:
        parts.append("Пока нет активной программы или тренировок — объяснять нечего. Начните с онбординга и плана.")
    docs = _kb_docs(facade, ["прогрессивная перегрузка почему меняется вес", "двойная прогрессия"], k=2)
    return AgentReply(intent="explain", text=" ".join(parts), actions=[], citations=docs, updated_entities=[])


def _handle_progress(facade: Any, user_id: str) -> AgentReply:
    progress = facade.get_progress(user_id)
    if not progress.summary:
        return AgentReply(
            intent="progress",
            text="Пока нет данных о тренировках. Завершите первую тренировку — и я покажу динамику.",
            actions=[],
            citations=[],
        )
    return AgentReply(
        intent="progress",
        text=progress.summary,
        actions=[{"tool": "get_progress", "summary": "сводка прогресса"}],
        citations=[],
        updated_entities=[],
    )


def _handle_nutrition(facade: Any, user_id: str, profile: UserProfile, text: str) -> AgentReply:
    low = (text or "").lower().replace("ё", "е")
    meal_type: str | None = None
    for word, mtype in _MEAL_WORDS:
        if word in low:
            meal_type = mtype
            break
    is_swap = any(w in low for w in ("замени", "поменяй", "другой", "другое")) and (
        meal_type is not None or "блюд" in low
    )
    docs = _kb_docs(facade, ["режим питания белок распределение", "белки жиры углеводы"], k=1)
    if is_swap:
        plan = facade.get_nutrition_plan(user_id) or facade.generate_nutrition_plan(user_id)
        day = next((d for d in plan.days if d.day_index == 1), plan.days[0] if plan.days else None)
        if day is None or not day.meals:
            return AgentReply(intent="swap_meal", text="Меню пока пустое — нечего заменять.", actions=[])
        target_idx = 0
        if meal_type is not None:
            target_idx = next((i for i, m in enumerate(day.meals) if m.meal_type == meal_type), 0)
        old_meal = day.meals[target_idx]
        new_plan = facade.swap_meal(user_id, day.day_index, target_idx)
        new_day = next((d for d in new_plan.days if d.day_index == day.day_index), day)
        new_meal = new_day.meals[target_idx] if target_idx < len(new_day.meals) else old_meal
        if new_meal.id == old_meal.id:
            return AgentReply(
                intent="swap_meal",
                text=f"Не нашёл альтернативу для «{old_meal.name}» с учётом ограничений — оставил блюдо прежним.",
                actions=[],
                citations=docs,
                updated_entities=[],
            )
        return AgentReply(
            intent="swap_meal",
            text=(
                f"Заменил «{old_meal.name}» на «{new_meal.name}» "
                f"({new_meal.kcal:.0f} ккал, белок {new_meal.protein_g:.0f} г)."
            ),
            actions=[{"tool": "swap_meal", "old": old_meal.id, "new": new_meal.id}],
            citations=docs,
            updated_entities=["nutrition"],
        )

    wants_plan = any(w in low for w in ("меню", "рацион", "пересмотри", "составь план", "план питания"))
    asks_numbers = any(w in low for w in ("сколько", "калор", "белк", "бжу", "норма"))
    if wants_plan:
        plan = facade.generate_nutrition_plan(user_id)
        return AgentReply(
            intent="nutrition_plan",
            text=(
                f"Составил план питания на неделю: {plan.calories:.0f} ккал в сутки, "
                f"белок {plan.protein_g:.0f} г, жиры {plan.fat_g:.0f} г, углеводы {plan.carbs_g:.0f} г. "
                "Меню — шаблон, блюда можно менять."
            ),
            actions=[{"tool": "generate_nutrition_plan", "summary": "меню на 7 дней"}],
            citations=_kb_docs(facade, ["похудение набор массы рацион"], k=2) or docs,
            updated_entities=["nutrition"],
        )
    if asks_numbers or "питани" in low or "еда" in low or "поесть" in low:
        calcs = facade.calc_profile_preview(profile)
        return AgentReply(
            intent="nutrition_question",
            text=(
                f"Ваш ориентир: {calcs.target_kcal:.0f} ккал в сутки, белок {calcs.protein_g:.0f} г, "
                f"жиры {calcs.fat_g:.0f} г, углеводы {calcs.carbs_g:.0f} г. "
                "Это общие рекомендации, не медицинская диета."
            ),
            actions=[{"tool": "calc_nutrition", "summary": "расчёт КБЖУ"}],
            citations=docs,
            updated_entities=[],
        )
    plan = facade.get_nutrition_plan(user_id) or facade.generate_nutrition_plan(user_id)
    return AgentReply(
        intent="nutrition_plan",
        text=f"План питания: {plan.calories:.0f} ккал, белок {plan.protein_g:.0f} г. Скажите, какое блюдо заменить.",
        actions=[],
        citations=_kb_docs(facade, ["рацион питание"], k=1),
        updated_entities=["nutrition"],
    )


def _handle_replan(facade: Any, user_id: str) -> AgentReply:
    plans = facade.generate_plan_options(user_id)
    lines = [f"Собрал {len(plans)} новых варианта программы:"]
    for plan in plans:
        lines.append(f"• {plan.variant}: {plan.summary}")
    lines.append("Выберите подходящий вариант в разделе «Программа».")
    return AgentReply(
        intent="replan",
        text=" ".join(lines),
        actions=[
            {
                "tool": "generate_plan_options",
                "count": len(plans),
                "plan_ids": [p.plan_id for p in plans],
            }
        ],
        citations=[],
        updated_entities=["plan_options"],
    )


def handle_message(facade: Any, user_id: str, text: str) -> AgentReply:
    """Единая точка входа чата: маршрутизация интентов и инструменты фасада."""
    raw = (text or "").strip()
    low = raw.lower().replace("ё", "е")
    profile = facade.get_profile(user_id)
    if profile is None:
        return AgentReply(
            intent="error",
            text="Сначала заполните профиль в онбординге — без него я не смогу подобрать нагрузку и питание.",
            actions=[],
            citations=[],
        )

    red = _handle_red_flags(facade, raw)
    if red is not None:
        return red

    loc = _location_from_text(raw)
    pain_words = any(w in low for w in _PAIN_WORDS)
    asked_replace = any(w in low for w in ("замен", "не могу", "из-за", "болит", "болит"))
    body_part_mentioned = loc["label"] != "не указана"
    if pain_words or (asked_replace and body_part_mentioned and "нет" not in low):
        return _handle_pain(facade, user_id, profile, raw)

    meal_word = any(w in low for w in ("завтрак", "обед", "ужин", "перекус", "блюд", "меню", "рацион", "питани", "калор", "белк", "бжу", "поесть"))
    if meal_word:
        return _handle_nutrition(facade, user_id, profile, raw)

    if any(w in low for w in ("заболел", "болею", "болезн", "простуд", "перерыв", "не тренировал", "пропустил")):
        return _handle_missed(facade, user_id, raw, profile)

    if any(w in low for w in ("замени", "поменяй упражнение", "заменить", "нет штанги", "нет тренажера", "нет гантел", "нет оборудован", "нет турника", "нет гир")):
        return _handle_substitute(facade, user_id, profile, raw)

    if any(w in low for w in ("почему", "зачем", "объясни", "откуда")):
        return _handle_explain(facade, user_id, raw)

    if any(w in low for w in ("прогресс", "результат", "успехи", "динамик", "как дела")):
        return _handle_progress(facade, user_id)

    if any(w in low for w in ("поменяй программу", "другую программу", "пересобери", "пересмотри программу", "другая программа", "новую программу", "перестрой")):
        return _handle_replan(facade, user_id)

    if any(w in low for w in ("привет", "здравств", "что умеешь", "помощь", "help", "как пользоваться")):
        return AgentReply(intent="help", text=_HELP_TEXT, actions=[], citations=[], updated_entities=[])

    docs = _kb_docs(facade, [raw], k=3)
    if docs:
        top = docs[0]
        snippet = " ".join(top.text.split())[:280]
        return AgentReply(
            intent="knowledge",
            text=f"Вот что есть в базе знаний: {top.title}. {snippet}",
            actions=[],
            citations=docs,
            updated_entities=[],
        )
    return AgentReply(
        intent="fallback",
        text="Не понял запрос. " + _HELP_TEXT,
        actions=[],
        citations=[],
        updated_entities=[],
    )
