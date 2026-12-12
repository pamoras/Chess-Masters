from core.difficulty import DIFFICULTY_LEVELS, DIFFICULTY_ORDER, get_level


def test_four_levels_in_increasing_strength():
    assert DIFFICULTY_ORDER == ["beginner", "intermediate", "advanced", "expert"]
    skills = [DIFFICULTY_LEVELS[k]["skill_level"] for k in DIFFICULTY_ORDER]
    depths = [DIFFICULTY_LEVELS[k]["depth"] for k in DIFFICULTY_ORDER]
    assert skills == sorted(skills) and depths == sorted(depths)
    assert all(0 <= s <= 20 for s in skills)


def test_unknown_level_falls_back():
    assert get_level("???")["label"] == "Intermediate"
