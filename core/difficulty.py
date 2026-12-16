"""Definisi tingkat kesulitan AI.

Dikalibrasi dengan mengukur rata-rata kerugian per langkah (ACPL) terhadap analisis Stockfish pada puluhan posisi,
lalu dipetakan ke skala perkiraan mirip rating Lichess memakai level Lichess yang rating-nya diketahui sebagai patokan.
Angka `elo` adalah PERKIRAAN KASAR, bukan rating resmi.

Parameter yang dikirim ke engine:
  skill_level   Skill Level Stockfish (0-20). Stockfish standar tidak bisa lebih lemah dari 0, jadi level
                terbawah memakai pelemahan sendiri (di bawah).
  depth         batas kedalaman pencarian
  movetime      batas waktu analisis (detik)
  multipv       jumlah langkah kandidat yang dipertimbangkan
  temperature   0/None = selalu terbaik; makin besar makin sering memilih langkah yang lebih buruk
  random_prob   peluang memainkan langkah legal acak (ceroboh)
"""

DIFFICULTY_ORDER = ["beginner", "intermediate", "advanced", "expert"]

DIFFICULTY_LEVELS = {
    "beginner": {
        "label": "Beginner",
        "description": "Sering salah langkah dan lupa menjaga bidaknya. Cocok untuk belajar dasar permainan.",
        "elo": 600, "skill_level": 20, "depth": 1, "movetime": 0.10,
        "multipv": 8, "temperature": 300, "random_prob": 0.10,
    },
    "intermediate": {
        "label": "Intermediate",
        "description": "Bermain wajar dan menjaga bidak, tapi masih kalah taktik 3-4 langkah ke depan.",
        "elo": 1100, "skill_level": 20, "depth": 3, "movetime": 0.30,
        "multipv": 6, "temperature": 150, "random_prob": 0.0,
    },
    "advanced": {
        "label": "Advanced",
        "description": "Bermain solid dan jarang membuat kesalahan besar. Menghukum langkah ceroboh.",
        "elo": 1800, "skill_level": 5, "depth": 5, "movetime": 0.50,
        "multipv": 1, "temperature": None, "random_prob": 0.0,
    },
    "expert": {
        "label": "Expert",
        "description": "Analisis terdalam dengan kekuatan penuh Stockfish. Tantangan sesungguhnya.",
        "elo": 3000, "skill_level": 20, "depth": 18, "movetime": 3.0,
        "multipv": 1, "temperature": None, "random_prob": 0.0,
    },
}

MAX_ELO = 3200
MAX_DEPTH = 20
MAX_MOVETIME = 3.0
ELO_NOTE = "Perkiraan kekuatan (skala mirip rating Lichess) berdasarkan pengukuran internal, bukan rating resmi."


def get_level(key: str) -> dict:
    return DIFFICULTY_LEVELS.get(key, DIFFICULTY_LEVELS["intermediate"])


def elo_text(level: dict) -> str:
    return f"~{level['elo']}+" if level["elo"] >= 3000 else f"~{level['elo']}"
