from core.difficulty import DIFFICULTY_LEVELS, DIFFICULTY_ORDER, MAX_ELO, elo_text, get_level


def test_four_levels_in_increasing_strength():
    assert DIFFICULTY_ORDER == ["beginner", "intermediate", "advanced", "expert"]
    lv = [DIFFICULTY_LEVELS[k] for k in DIFFICULTY_ORDER]
    elos = [l["elo"] for l in lv]
    assert elos == sorted(elos) and len(set(elos)) == 4 and elos[-1] <= MAX_ELO
    depths = [l["depth"] for l in lv]
    assert depths == sorted(depths)
    assert all(0 <= l["skill_level"] <= 20 for l in lv)


def test_weakening_parameters_decrease_with_level():
    temps = [DIFFICULTY_LEVELS[k]["temperature"] or 0 for k in DIFFICULTY_ORDER]
    assert temps == sorted(temps, reverse=True)                  # makin kuat = makin sedikit noise
    rnd = [DIFFICULTY_LEVELS[k]["random_prob"] for k in DIFFICULTY_ORDER]
    assert rnd == sorted(rnd, reverse=True) and rnd[0] > 0 and rnd[-1] == 0
    assert DIFFICULTY_LEVELS["expert"]["temperature"] is None and DIFFICULTY_LEVELS["expert"]["multipv"] == 1


def test_beginner_is_clearly_below_stockfish_floor():
    # Stockfish standar tak bisa di bawah Skill Level 0 (~1400): Beginner harus jauh lebih lemah dari itu.
    assert DIFFICULTY_LEVELS["beginner"]["elo"] <= 800
    assert DIFFICULTY_LEVELS["beginner"]["depth"] <= 2


def test_elo_text_and_unknown_fallback():
    assert elo_text(DIFFICULTY_LEVELS["beginner"]) == "~600"
    assert elo_text(DIFFICULTY_LEVELS["expert"]) == "~3000+"
    assert get_level("???")["label"] == "Intermediate"
