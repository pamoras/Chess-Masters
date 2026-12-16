import random
from collections import Counter

import chess
import pytest

from core.move_picker import MATE_CAP, choose_move

M = [chess.Move.from_uci(u) for u in ("e2e4", "d2d4", "g1f3", "a2a3")]
CANDS = [(M[0], 50), (M[1], 20), (M[2], -30), (M[3], -250)]        # urut terbaik dulu
LEGAL = list(chess.Board().legal_moves)


def sample(n=4000, **kw):
    rng = random.Random(1)
    return Counter(choose_move(CANDS, LEGAL, rng=rng, **kw) for _ in range(n))


def test_no_temperature_always_best():
    assert set(sample(200, temperature=None, random_prob=0.0)) == {M[0]}


def test_low_temperature_nearly_always_best_high_temperature_spreads():
    low, high = sample(temperature=5, random_prob=0), sample(temperature=800, random_prob=0)
    assert low[M[0]] / 4000 > 0.95
    assert high[M[0]] / 4000 < 0.45 and high[M[3]] / 4000 > 0.15


def test_better_moves_are_chosen_more_often():
    c = sample(temperature=100, random_prob=0)
    assert c[M[0]] > c[M[1]] > c[M[2]] > c[M[3]] > 0


def test_random_prob_one_is_uniform_over_all_legal_moves_even_outside_candidates():
    c = sample(8000, temperature=None, random_prob=1.0)
    assert len(c) == len(LEGAL) and max(c.values()) < 3 * min(c.values())
    assert any(m not in [x for x, _ in CANDS] for m in c)


def test_random_prob_fraction_matches_expectation():
    c = sample(6000, temperature=None, random_prob=0.2)
    assert 0.78 < c[M[0]] / 6000 + 0.0 < 0.90                         # 80% terbaik + sedikit kebetulan dari acak


def test_mate_score_is_capped_but_still_dominates():
    cands = [(M[0], 100000), (M[1], 0), (M[2], -50)]
    rng = random.Random(3)
    picks = Counter(choose_move(cands, LEGAL, 300, 0.0, rng) for _ in range(2000))
    assert picks[M[0]] / 2000 > 0.9
    assert MATE_CAP < 100000


def test_empty_candidates_fall_back_to_legal_and_no_legal_raises():
    rng = random.Random(0)
    assert choose_move([], LEGAL, 100, 0.0, rng) in LEGAL
    with pytest.raises(ValueError):
        choose_move(CANDS, [], 100, 0.0, rng)


def test_single_candidate_returned():
    assert choose_move([(M[1], 0)], LEGAL, 500, 0.0, random.Random(0)) == M[1]
