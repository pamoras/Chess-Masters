"""Struktur pendukung sesi permainan: mode, info pemain, dan jam."""
from __future__ import annotations

from dataclasses import dataclass

import chess


class GameMode:
    LOCAL = "local"
    AI = "ai"
    PRACTICE = "practice"


@dataclass
class PlayerInfo:
    name: str
    is_ai: bool = False
    subtitle: str = ""


class GameClock:
    """Jam hitung-maju (waktu yang dipakai tiap pemain)."""

    def __init__(self):
        self.elapsed = {chess.WHITE: 0.0, chess.BLACK: 0.0}

    def reset(self) -> None:
        self.elapsed = {chess.WHITE: 0.0, chess.BLACK: 0.0}

    def tick(self, dt: float, color: bool) -> None:
        self.elapsed[color] += dt

    def snapshot(self) -> tuple[float, float]:
        return (self.elapsed[chess.WHITE], self.elapsed[chess.BLACK])

    def restore(self, snap: tuple[float, float]) -> None:
        self.elapsed[chess.WHITE], self.elapsed[chess.BLACK] = snap

    @staticmethod
    def fmt(seconds: float) -> str:
        s = int(seconds)
        h, rem = divmod(s, 3600)
        m, s = divmod(rem, 60)
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
