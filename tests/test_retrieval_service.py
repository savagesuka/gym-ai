from gym_ai.retrieval.models import RetrievedDoc, SearchFilters


def test_find_exercises_contract(seed_service):
    docs = seed_service.find_exercises("упражнение на грудь без штанги", k=5)
    assert docs
    assert all(isinstance(d, RetrievedDoc) for d in docs)
    assert all(d.kind == "exercise" for d in docs)
    for d in docs:
        assert "barbell" not in d.metadata["equipment"]
        muscles = set(d.metadata["primary_muscles"]) | set(d.metadata["secondary_muscles"])
        assert "chest" in muscles


def test_find_exercises_bodyweight_only(seed_service):
    docs = seed_service.find_exercises("упражнения только с собственным весом", k=5)
    assert docs
    for d in docs:
        assert set(d.metadata["equipment"]) <= {"bodyweight"}


def test_find_knowledge_protein(seed_service):
    docs = seed_service.find_knowledge("сколько белка при похудении", k=3)
    assert docs
    assert all(d.kind == "knowledge" for d in docs)
    assert "seed_calorie_deficit" in [d.id for d in docs]


def test_find_knowledge_returns_dict(seed_service):
    docs = seed_service.find_knowledge("сколько нужно спать для восстановления", k=3)
    assert docs
    assert "seed_sleep" in [d.id for d in docs]


def test_substitute_exercise_knee_pain(seed_service):
    docs = seed_service.substitute_exercise("barbell_back_squat", "knee_pain", k=3)
    assert docs
    for d in docs:
        assert d.id != "barbell_back_squat"
        assert "knee_load" not in d.metadata.get("load_tags", [])
        assert d.metadata.get("why")
        assert isinstance(d.metadata["why"], str)


def test_substitute_exercise_equipment_constraint(seed_service):
    docs = seed_service.substitute_exercise(
        "barbell_back_squat",
        "knee_pain",
        constraints=SearchFilters(include_equipment=["dumbbell"]),
        k=5,
    )
    assert docs
    for d in docs:
        assert set(d.metadata["equipment"]) <= {"dumbbell", "bodyweight"}


def test_explicit_filters_override_detected(seed_service):
    docs = seed_service.find_exercises(
        "упражнения на грудь без штанги",
        filters={"include_muscles": ["triceps"]},
        k=5,
    )
    for d in docs:
        muscles = set(d.metadata["primary_muscles"]) | set(d.metadata["secondary_muscles"])
        assert "triceps" in muscles
        assert d.metadata["equipment"].count("barbell") == 0 if isinstance(d.metadata["equipment"], str) else "barbell" not in d.metadata["equipment"]


def test_metadata_matches_contract(seed_service):
    docs = seed_service.find_exercises("присед", k=3)
    assert docs
    d = docs[0]
    assert set(type(d).model_fields) >= {"id", "kind", "title", "text", "score", "metadata", "source"}
    assert d.source
