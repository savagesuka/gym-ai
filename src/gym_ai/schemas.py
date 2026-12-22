"""Pydantic-контракты gym-ai (K-2).

Единые модели данных для всех слоёв: UI, AGENT, retrieval-фасад, storage.
Изменения контракта — только обратно совместимые (новые поля с дефолтами).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Sex = Literal["male", "female"]
Goal = Literal["cut", "maintain", "bulk"]
Experience = Literal["beginner", "intermediate", "advanced"]
Place = Literal["gym", "home"]
ActivityLevel = Literal["sedentary", "light", "moderate", "high"]
DocKind = Literal["exercise", "knowledge", "meal"]
Variant = Literal["conservative", "balanced", "intense"]
MealType = Literal["breakfast", "lunch", "dinner", "snack"]
ChangeType = Literal[
    "increase_weight",
    "increase_reps",
    "hold",
    "decrease_weight",
    "deload",
    "replace",
    "change_sets",
    "rotate_reps",
    "no_change",
]


class GymModel(BaseModel):
    """Базовая модель: неизвестные поля игнорируются (совместимость вперёд)."""

    model_config = ConfigDict(extra="ignore")


class UserProfile(GymModel):
    user_id: str
    name: str = ""
    sex: Sex
    age: int
    height_cm: float
    weight_kg: float
    goal: Goal
    experience: Experience
    days_per_week: int
    training_place: Place
    equipment: list[str] = Field(default_factory=list)
    injuries: list[str] = Field(default_factory=list)
    medical_notes: list[str] = Field(default_factory=list)
    dietary: list[str] = Field(default_factory=list)
    disliked_products: list[str] = Field(default_factory=list)
    sleep_hours: float = 7.0
    steps_per_day: int = 5000
    activity_level: ActivityLevel = "light"
    updated_at: str = ""


class Exercise(GymModel):
    id: str
    name_ru: str
    name_en: str = ""
    aliases: list[str] = Field(default_factory=list)
    primary_muscles: list[str] = Field(default_factory=list)
    secondary_muscles: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)
    movement_pattern: str = ""
    difficulty: str = "beginner"
    technique: list[str] = Field(default_factory=list)
    mistakes: list[str] = Field(default_factory=list)
    contraindications: list[str] = Field(default_factory=list)
    substitutes: list[str] = Field(default_factory=list)
    media_url: str = ""
    source: str = ""
    license: str = ""


class RetrievedDoc(GymModel):
    id: str
    kind: DocKind
    title: str
    text: str
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)
    source: str = ""


class SearchFilters(GymModel):
    """Фильтры поиска (семантика R-4 + обратно совместимые расширения RAG)."""

    include_muscles: list[str] = Field(default_factory=list)
    exclude_muscles: list[str] = Field(default_factory=list)
    include_equipment: list[str] = Field(default_factory=list)
    exclude_equipment: list[str] = Field(default_factory=list)
    exclude_load_tags: list[str] = Field(default_factory=list)
    difficulty_max: str | None = None
    category: str | None = None
    goals: list[str] = Field(default_factory=list)
    levels: list[str] = Field(default_factory=list)
    home_context: bool = False
    prefer_ids: list[str] = Field(default_factory=list)
    family_ids: list[str] = Field(default_factory=list)
    exclude_ids: list[str] = Field(default_factory=list)


class PlanExercise(GymModel):
    exercise_id: str
    name_ru: str
    sets: int
    rep_min: int
    rep_max: int
    rest_sec: int
    target_weight_kg: float | None = None
    rir: int | None = None
    target_reps: int | None = None
    note: str = ""
    technique_short: str = ""


class WorkoutDay(GymModel):
    day_index: int
    title: str
    focus_muscles: list[str] = Field(default_factory=list)
    exercises: list[PlanExercise] = Field(default_factory=list)
    estimated_minutes: int = 45


class WeekPlan(GymModel):
    plan_id: str
    user_id: str
    variant: Variant
    created_at: str = ""
    goal: Goal
    split_name: str
    days_per_week: int
    days: list[WorkoutDay] = Field(default_factory=list)
    summary: str = ""
    rationale: str = ""
    citations: list[str] = Field(default_factory=list)


class SetLog(GymModel):
    set_index: int
    weight_kg: float | None = None
    reps: int
    rpe: float | None = None
    done: bool = True


class ExerciseLog(GymModel):
    exercise_id: str
    target_sets: int
    target_rep_min: int
    target_rep_max: int
    target_weight_kg: float | None = None
    sets: list[SetLog] = Field(default_factory=list)
    note: str = ""
    pain: bool = False
    pain_location: str | None = None
    substituted_from: str | None = None


class Readiness(GymModel):
    sleep_quality: int = 3
    soreness: int = 3
    energy: int = 3
    stress: int = 3


class WorkoutLog(GymModel):
    log_id: str
    user_id: str
    plan_id: str
    day_index: int = 1
    date: str = ""
    entries: list[ExerciseLog] = Field(default_factory=list)
    readiness: Readiness = Field(default_factory=Readiness)
    duration_min: int | None = None
    note: str = ""


class Change(GymModel):
    exercise_id: str
    exercise_name: str = ""
    change_type: ChangeType
    field: str = ""
    old_value: Any = None
    new_value: Any = None
    reason: str = ""


class AdaptationResult(GymModel):
    next_day: WorkoutDay
    changes: list[Change] = Field(default_factory=list)
    summary: str = ""
    flags: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class ExerciseState(GymModel):
    consecutive_failures: int = 0
    stagnant_weeks: int = 0
    last_e1rm: float | None = None
    last_weight_kg: float | None = None


class PlanState(GymModel):
    plan_id: str
    user_id: str
    last_deload_at: str | None = None
    last_log_at: str | None = None
    exercise_states: dict[str, ExerciseState] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list)


class MealIngredient(GymModel):
    product_id: str
    grams: float


class Meal(GymModel):
    id: str
    name: str
    meal_type: MealType
    kcal: float
    protein_g: float
    fat_g: float
    carbs_g: float
    tags: list[str] = Field(default_factory=list)
    ingredients: list[MealIngredient] = Field(default_factory=list)
    minutes: int = 15
    instructions_short: str = ""


class DayMenu(GymModel):
    day_index: int
    meals: list[Meal] = Field(default_factory=list)
    totals: dict[str, float] = Field(default_factory=dict)


class NutritionPlan(GymModel):
    user_id: str
    goal: Goal
    bmr: float
    tdee: float
    calories: float
    protein_g: float
    fat_g: float
    carbs_g: float
    days: list[DayMenu] = Field(default_factory=list)
    notes: str = ""
    citations: list[str] = Field(default_factory=list)


class AgentReply(GymModel):
    text: str
    actions: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[RetrievedDoc] = Field(default_factory=list)
    updated_entities: list[str] = Field(default_factory=list)
    intent: str = "other"


class ProfileCalculations(GymModel):
    bmi: float
    bmr: float
    tdee: float
    target_kcal: float
    protein_g: float
    fat_g: float
    carbs_g: float
    weekly_rate_kg: float
    eta_weeks: float | None = None
    warnings: list[str] = Field(default_factory=list)


class BodyWeightEntry(GymModel):
    date: str
    weight_kg: float


class ProgressSummary(GymModel):
    weight_series: list[BodyWeightEntry] = Field(default_factory=list)
    weekly_volume: list[dict[str, Any]] = Field(default_factory=list)
    adherence: dict[str, Any] = Field(default_factory=dict)
    prs: list[dict[str, Any]] = Field(default_factory=list)
    readiness_avg: dict[str, float] = Field(default_factory=dict)
    summary: str = ""
