"""Pemilihan langkah 'manusiawi' dari beberapa kandidat terbaik Stockfish.

Stockfish standar tidak bisa dilemahkan di bawah Skill Level 0, yang masih terlalu kuat untuk pemula.
Solusinya: minta beberapa langkah terbaik (MultiPV) lalu pilih secara acak berbobot:
    bobot = exp(-(skor_terbaik - skor_langkah) / temperature)
Temperature kecil -> hampir selalu langkah terbaik; besar -> sering memilih langkah buruk.
`random_prob` menambahkan kemungkinan langkah legal acak murni (salah lihat / ceroboh).
"""
from __future__ import annotations

import math
import random

import chess

MATE_CAP = 1500   # skor mate dibatasi agar noise tetap berlaku, tapi mate tetap sangat disukai


def clamp_score(cp: int) -> int:
    return max(-MATE_CAP, min(MATE_CAP, cp))


def choose_move(candidates: list[tuple[chess.Move, int]], legal: list[chess.Move], temperature: float | None,
                random_prob: float, rng: random.Random) -> chess.Move:
    """candidates: [(langkah, skor dari sudut pandang pemain yang melangkah)], urut terbaik dulu."""
    if not legal:
        raise ValueError("Tidak ada langkah legal")
    if random_prob > 0 and rng.random() < random_prob:
        return rng.choice(legal)
    if not candidates:
        return rng.choice(legal)
    if temperature is None or len(candidates) == 1:
        return candidates[0][0]
    scores = [clamp_score(cp) for _, cp in candidates]
    best = max(scores)
    weights = [math.exp(-(best - s) / temperature) for s in scores]
    return rng.choices([m for m, _ in candidates], weights=weights, k=1)[0]
