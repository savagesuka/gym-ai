"""Расчёт калорий и БЖУ под цель профиля (A-1)."""

from __future__ import annotations

from ..schemas import ProfileCalculations, UserProfile
from . import profile as profile_mod

KCAL_PER_KG = 7700.0
ETA_REFERENCE_SHARE = 0.05  # срок до изменения массы на 5% тела


def _round1(value: float) -> float:
    return round(float(value), 1)


def calc_profile_preview(profile: UserProfile) -> ProfileCalculations:
    """Целевые калории, макросы, темп и предупреждения.

    Формулы:
    - BMR: 10*вес + 6.25*рост - 5*возраст + (5 муж / -161 жен);
    - TDEE = BMR * K активности (sedentary 1.2, light 1.375, moderate 1.55,
      high 1.725; +-0.05 за шаги, итог в [1.2, 1.9]);
    - cut: TDEE * 0.85, но не ниже max(BMR, 1500 муж / 1200 жен);
    - maintain: TDEE; bulk: TDEE * 1.10;
    - белок: 2.0 г/кг (cut), 1.8 г/кг (maintain/bulk); жиры: 0.9 г/кг (мин 0.7),
      углеводы — остаток калорий; при углеводах < 100 г жиры снижаются до 0.7 г/кг.
    """
    bmi_value = profile_mod.bmi(profile.weight_kg, profile.height_cm)
    bmr = profile_mod.bmr_mifflin(profile.sex, profile.weight_kg, profile.height_cm, profile.age)
    tdee_value = profile_mod.tdee(bmr, profile.activity_level, profile.steps_per_day)

    warnings: list[str] = []
    sex_floor = 1500.0 if profile.sex == "male" else 1200.0
    floor = max(bmr, sex_floor)
    goal = profile.goal

    if profile.age < 18:
        warnings.append(
            "Возраст меньше 18 лет: программу тренировок и питания согласуйте с врачом и родителями."
        )
    if profile.age > 60:
        warnings.append("Возраст старше 60 лет: перед началом нагрузок проконсультируйтесь с врачом.")
    if bmi_value >= 30:
        warnings.append("ИМТ 30 и выше: перед нагрузками и дефицитом калорий проконсультируйтесь с врачом.")
    if profile.medical_notes:
        notes = ", ".join(profile.medical_notes)
        warnings.append(
            f"Есть медицинские заметки ({notes}): согласуйте тренировки и питание с врачом; "
            "агрессивный дефицит не назначается."
        )
    if profile.sleep_hours < 6:
        warnings.append("Сон меньше 6 часов замедляет восстановление и повышает риск перетренированности.")

    weekly_rate = 0.0
    if goal == "cut" and bmi_value < 18.5:
        warnings.append(
            "ИМТ ниже 18,5: дефицит калорий не рекомендуется — калорийность оставлена на уровне поддержки; "
            "цель стоит пересмотреть со специалистом."
        )
        target_kcal = tdee_value
    else:
        target_kcal = tdee_value
        if goal == "cut":
            raw = tdee_value * 0.85
            target_kcal = raw
            if target_kcal < floor:
                target_kcal = floor
                warnings.append(
                    f"Целевая калорийность поднята до безопасного минимума {floor:.0f} ккал (дефицит ограничен)."
                )
        elif goal == "bulk":
            target_kcal = tdee_value * 1.10

    if goal == "cut" and target_kcal < tdee_value:
        deficit = tdee_value - target_kcal
        weekly_rate = min(deficit * 7.0 / KCAL_PER_KG, 0.01 * profile.weight_kg)
    elif goal == "bulk" and target_kcal > tdee_value:
        surplus = target_kcal - tdee_value
        weekly_rate = min(surplus * 7.0 / KCAL_PER_KG, 0.005 * profile.weight_kg)

    protein_g = profile.weight_kg * (2.0 if goal == "cut" else 1.8)
    fat_g = profile.weight_kg * 0.9
    carbs_g = (target_kcal - protein_g * 4.0 - fat_g * 9.0) / 4.0
    if carbs_g < 100.0:
        fat_g = profile.weight_kg * 0.7
        carbs_g = (target_kcal - protein_g * 4.0 - fat_g * 9.0) / 4.0
    if carbs_g < 0.0:
        carbs_g = 0.0
        fat_g = max(0.0, (target_kcal - protein_g * 4.0) / 9.0)

    eta_weeks: float | None = None
    if weekly_rate > 0:
        eta_weeks = round(profile.weight_kg * ETA_REFERENCE_SHARE / weekly_rate, 1)

    return ProfileCalculations(
        bmi=_round1(bmi_value),
        bmr=_round1(bmr),
        tdee=_round1(tdee_value),
        target_kcal=_round1(target_kcal),
        protein_g=_round1(protein_g),
        fat_g=_round1(fat_g),
        carbs_g=_round1(carbs_g),
        weekly_rate_kg=round(weekly_rate, 2),
        eta_weeks=eta_weeks,
        warnings=warnings,
    )
