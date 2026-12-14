"""Definisi tingkat kesulitan AI. Parameter dipakai oleh engine Stockfish (Tahap 5)."""

DIFFICULTY_ORDER = ["beginner", "intermediate", "advanced", "expert"]

DIFFICULTY_LEVELS = {
    "beginner": {
        "label": "Beginner",
        "description": "Bermain santai dan sering salah langkah. Cocok untuk belajar dasar permainan.",
        "skill_level": 1, "depth": 4, "movetime": 0.3,
    },
    "intermediate": {
        "label": "Intermediate",
        "description": "Strategi menengah dengan taktik sederhana. Lawan seimbang untuk pemain rutin.",
        "skill_level": 8, "depth": 8, "movetime": 0.8,
    },
    "advanced": {
        "label": "Advanced",
        "description": "Bermain kuat dan jarang membuat kesalahan. Siap menghukum langkah ceroboh.",
        "skill_level": 14, "depth": 12, "movetime": 1.5,
    },
    "expert": {
        "label": "Expert",
        "description": "Analisis paling dalam dengan kekuatan penuh Stockfish. Tantangan sesungguhnya.",
        "skill_level": 20, "depth": 18, "movetime": 3.0,
    },
}

MAX_SKILL = 20
MAX_DEPTH = 20
MAX_MOVETIME = 3.0


def get_level(key: str) -> dict:
    return DIFFICULTY_LEVELS.get(key, DIFFICULTY_LEVELS["intermediate"])
