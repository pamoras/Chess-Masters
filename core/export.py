"""Ekspor permainan ke file PGN di folder exports/."""
from __future__ import annotations

import re
from pathlib import Path

from core.constants import BASE_DIR
from database.game_repository import GameRecord, local_dt

EXPORT_DIR = BASE_DIR / "exports"


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")[:20] or "player"


def export_pgn(rec: GameRecord, folder: Path | None = None) -> Path:
    """Tulis PGN permainan ke exports/ dan kembalikan path file."""
    folder = Path(folder) if folder is not None else Path(EXPORT_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = local_dt(rec.start_time).strftime("%Y%m%d-%H%M")
    path = folder / f"game-{rec.id}-{stamp}-{_slug(rec.white_name)}-vs-{_slug(rec.black_name)}.pgn"
    path.write_text(rec.pgn.rstrip() + "\n", encoding="utf-8")
    return path
