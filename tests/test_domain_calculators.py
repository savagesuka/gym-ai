import pytest
from agent_support import fixture_profile

from gym_ai.domain import profile as profile_domain
from gym_ai.domain.nutrition import calc_profile_preview
from gym_ai.schemas import UserProfile


def test_anthropometry_and_tdee_p01():
    p = fixture_profile("p01")  # женщина 28 лет, 165 см, 72 кг, moderate, 6000 шагов
    bmr = profile_domain.bmr_mifflin(p.sex, p.weight_kg, p.height_cm, p.age)
    assert bmr == pytest.approx(1450.25, abs=0.01)
    assert profile_domain.bmi(p.weight_kg, p.height_cm) == pytest.approx(26.45, abs=0.02)
    assert profile_domain.activity_factor(p.activity_level, p.steps_per_day) == pytest.approx(1.55)
    tdee = profile_domain.tdee(bmr, p.activity_level, p.steps_per_day)
    assert tdee == pytest.approx(2247.89, abs=0.05)


def test_calc_preview_cut_p01():
    p = fixture_profile("p01")
    c = calc_profile_preview(p)
    assert c.target_kcal == pytest.approx(1910.7, abs=0.1)
    assert c.protein_g == pytest.approx(144.0)
    assert c.fat_g == pytest.approx(64.8)
    assert c.carbs_g == pytest.approx(187.9, abs=0.2)
    assert c.eta_weeks is not None and c.eta_weeks > 0
    assert c.weekly_rate_kg == pytest.approx(0.31, abs=0.01)
    assert c.warnings == []
    macro_kcal = c.protein_g * 4 + c.fat_g * 9 + c.carbs_g * 4
    assert macro_kcal == pytest.approx(c.target_kcal, rel=0.02)


def test_calc_preview_bulk_maintain_cut_relations():
    bulk = calc_profile_preview(fixture_profile("p03"))
    assert bulk.target_kcal > bulk.tdee
    assert bulk.weekly_rate_kg > 0 and bulk.eta_weeks is not None

    maintain = calc_profile_preview(fixture_profile("p04"))
    assert maintain.target_kcal == pytest.approx(maintain.tdee, abs=0.1)
    assert maintain.weekly_rate_kg == 0.0
    assert maintain.eta_weeks is None

    cut = calc_profile_preview(fixture_profile("p02"))
    assert cut.target_kcal < cut.tdee


def test_calc_preview_floor_and_warnings_for_low_weight_cut():
    p = UserProfile(
        user_id="low",
        sex="female",
        age=25,
        height_cm=155,
        weight_kg=45,
        goal="cut",
        experience="beginner",
        days_per_week=3,
        training_place="gym",
        activity_level="sedentary",
        steps_per_day=3000,
    )
    c = calc_profile_preview(p)
    assert c.target_kcal == pytest.approx(1200.0, abs=0.1)
    assert any("минимум" in w or "минимума" in w for w in c.warnings)
    assert c.protein_g == pytest.approx(90.0)
    assert c.carbs_g >= 0


def test_calc_preview_bmi_below_18_5_cut_keeps_maintenance():
    p = UserProfile(
        user_id="under",
        sex="female",
        age=24,
        height_cm=170,
        weight_kg=42,
        goal="cut",
        experience="beginner",
        days_per_week=3,
        training_place="gym",
        activity_level="light",
    )
    c = calc_profile_preview(p)
    assert c.target_kcal == pytest.approx(c.tdee, abs=0.1)
    assert c.weekly_rate_kg == 0
    assert any("18,5" in w for w in c.warnings)


def test_calc_preview_medical_notes_and_sleep_warnings():
    viktor = calc_profile_preview(fixture_profile("p10"))
    assert any("гипертони" in w and "врач" in w for w in viktor.warnings)
    pavel = calc_profile_preview(fixture_profile("p08"))
    assert any("Сон" in w for w in pavel.warnings)  # сон 5 часов


def test_calc_preview_carbs_below_100_triggers_low_fat_branch():
    p = UserProfile(
        user_id="heavy",
        sex="female",
        age=30,
        height_cm=170,
        weight_kg=150,
        goal="cut",
        experience="beginner",
        days_per_week=2,
        training_place="gym",
        activity_level="sedentary",
        steps_per_day=2000,
    )
    c = calc_profile_preview(p)
    assert c.carbs_g < 100
    assert c.fat_g == pytest.approx(150 * 0.7, abs=0.1)
    assert c.carbs_g >= 0
    assert 0.5 <= c.protein_g <= 2.2 * 150
