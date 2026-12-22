"""Антропометрия: BMI, BMR (Mifflin–St Jeor), TDEE (A-1)."""

from __future__ import annotations

ACTIVITY_FACTORS: dict[str, float] = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "high": 1.725,
}


def bmi(weight_kg: float, height_cm: float) -> float:
    """Индекс массы тела."""
    height_m = height_cm / 100.0
    if height_m <= 0:
        raise ValueError("height_cm must be positive")
    return weight_kg / (height_m * height_m)


def bmr_mifflin(sex: str, weight_kg: float, height_cm: float, age: int) -> float:
    """Базовый метаболизм по формуле Миффлина — Сан Жеора."""
    base = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age
    return base + (5.0 if sex == "male" else -161.0)


def activity_factor(activity_level: str, steps_per_day: int = 5000) -> float:
    """Коэффициент активности с поправкой на шаги (итог в [1.2, 1.9])."""
    factor = ACTIVITY_FACTORS.get(activity_level, 1.375)
    if steps_per_day >= 10_000:
        factor += 0.05
    elif steps_per_day < 4_000:
        factor -= 0.05
    return max(1.2, min(1.9, factor))


def tdee(bmr: float, activity_level: str, steps_per_day: int = 5000) -> float:
    """Суточный расход энергии."""
    return bmr * activity_factor(activity_level, steps_per_day)
