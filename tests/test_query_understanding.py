
import pytest

from gym_ai.retrieval.models import SearchFilters
from gym_ai.retrieval.query_understanding import normalize


def _norm(query: str, filters=None):
    return normalize(query, filters)


CASES = [
    # query, expected filters, expected meta fields
    ("упражнение на грудь без штанги", {"include_muscles": ["chest"], "exclude_equipment": ["barbell"]}, {}),
    ("чем качать спину дома, если есть только гантели и резинки", {"include_muscles": ["back_lats", "back_upper"], "include_equipment": ["dumbbell", "bands"], "home_context": True}, {}),
    ("упражнения на ноги без тренажёров", {"include_muscles": ["quads", "hamstrings", "glutes", "calves"], "exclude_equipment": ["machine"]}, {}),
    ("упражнения только с собственным весом", {"include_equipment": ["bodyweight"]}, {}),
    ("упражнения с гирей", {"include_equipment": ["kettlebell"]}, {}),
    ("упражнения на спину на турнике", {"include_muscles": ["back_lats", "back_upper"], "include_equipment": ["pullup_bar"]}, {}),
    ("приседания без нагрузки на колени", {"exclude_load_tags": ["knee_load"]}, {}),
    ("упражнения на плечи без жимов над головой", {"include_muscles": ["shoulders_front", "shoulders_side", "shoulders_rear"], "exclude_load_tags": ["shoulder_overhead"]}, {}),
    ("болит колено после приседаний", {"exclude_load_tags": ["knee_load"]}, {"pain_detected": True}),
    ("боль в пояснице после становой тяги", {"exclude_load_tags": ["lower_back_load"]}, {"pain_detected": True, "exercise_hints": ["barbell_deadlift"]}),
    ("плечо болит при жиме над головой", {"exclude_load_tags": ["shoulder_overhead"]}, {"pain_detected": True}),
    ("запястья болят после жима", {"exclude_load_tags": ["wrist_load"]}, {"pain_detected": True}),
    ("программа для новичка на 3 дня", {"difficulty_max": "beginner", "levels": ["beginner"]}, {}),
    ("программа на массу", {"goals": ["bulk"]}, {}),
    ("как похудеть и не потерять мышцы", {"goals": ["cut"]}, {}),
    ("сушка тела", {"goals": ["cut"]}, {}),
    ("бицуха: какие упражнения качать", {"include_muscles": ["biceps"]}, {}),
    ("румынка техника", {}, {"exercise_hints": ["romanian_deadlift"]}),
    ("болгарка: как правильно выполнять", {}, {"exercise_hints": ["split_squat_dumbbell"]}),
    ("молотки на руки", {"include_muscles": ["biceps", "triceps"]}, {"exercise_hints": ["hammer_curl"]}),
    ("трицепс на блоке", {"include_muscles": ["triceps"], "include_equipment": ["cable"]}, {}),
    ("прокачать банку без железа", {"include_muscles": ["chest"], "exclude_equipment": ["barbell", "dumbbell", "machine", "cable", "kettlebell"]}, {}),
    ("упражнения на спину", {"include_muscles": ["back_lats", "back_upper"]}, {}),
    ("колени болят", {"exclude_load_tags": ["knee_load"]}, {"pain_detected": True}),
    ("упражнения без гантелей", {"exclude_equipment": ["dumbbell"]}, {}),
    ("тренировка дома", {"home_context": True}, {}),
    ("упражнения на силу", {}, {"tags": ["strength"]}),
    ("как улучшить прогрессию", {}, {"kb_topics": ["progressive_overload"]}),
    ("сколько белка при похудении", {"goals": ["cut"]}, {"kb_topics": ["protein_fats_carbs"]}),
    ("средний уровень подготовки", {"difficulty_max": "intermediate", "levels": ["intermediate"]}, {}),
    ("программа для опытных", {"difficulty_max": "advanced", "levels": ["advanced"]}, {}),
    ("поддержание веса", {"goals": ["maintain"]}, {}),
    ("упражнения для предплечий и силы хвата", {"include_muscles": ["forearms"]}, {"tags": ["strength"]}),
    ("какие упражнения можно делать только на тренажёрах", {"include_equipment": ["machine"]}, {}),
    ("замена приседу при боли в колене", {"exclude_load_tags": ["knee_load"]}, {"pain_detected": True, "exercise_hints": ["barbell_back_squat"]}),
    ("без штанги и без нагрузки на колени", {"exclude_equipment": ["barbell"], "exclude_load_tags": ["knee_load"]}, {}),
    ("можно ли качать пресс при боли в пояснице", {"include_muscles": ["abs", "lower_back"], "exclude_load_tags": ["lower_back_load"]}, {"pain_detected": True}),
]


@pytest.mark.parametrize("query,expected_filters,expected_meta", CASES)
def test_query_understanding_cases(query, expected_filters, expected_meta):
    clean, filters, meta = _norm(query)
    assert clean
    for field, value in expected_filters.items():
        actual = getattr(filters, field)
        assert actual == value, f"{query!r}: {field} = {actual!r}, expected {value!r}"
    for field, value in expected_meta.items():
        assert meta.get(field) == value, f"{query!r}: meta[{field!r}] = {meta.get(field)!r}"


def test_filters_merge_explicit_priority():
    explicit = SearchFilters(
        include_muscles=["triceps"],
        exclude_equipment=["barbell"],
        exclude_load_tags=["wrist_load"],
        difficulty_max="intermediate",
    )
    _clean, filters, _meta = normalize("упражнение на грудь без гантелей для новичка", explicit)
    assert filters.include_muscles == ["triceps"]
    assert filters.difficulty_max == "intermediate"
    # жёсткие исключения объединяются
    assert set(filters.exclude_equipment) == {"barbell", "dumbbell"}
    assert "wrist_load" in filters.exclude_load_tags


def test_clean_query_contains_original_and_expansion():
    clean, _filters, meta = normalize("румынка техника")
    assert "румынка" in clean
    assert meta["expansions"]
    assert any("Румын" in e for e in meta["expansions"])


def test_slang_detection_meta():
    _clean, filters, _meta = normalize("бицуху качать")
    assert "biceps" in filters.include_muscles
