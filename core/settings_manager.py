"""Memuat dan menyimpan pengaturan aplikasi dari/ke config/settings.json."""
import json
import logging
from typing import Any

from core.constants import SETTINGS_FILE, DEFAULT_RESOLUTION

log = logging.getLogger(__name__)

DEFAULTS: dict[str, Any] = {
    "sound": True,
    "animation": True,
    "board_theme": "classic",
    "piece_theme": "default",
    "fullscreen": False,
    "resolution": list(DEFAULT_RESOLUTION),
    "ai_difficulty": "intermediate",
    "player_name": "Player",
    "player2_name": "Player 2",
    "auto_flip": False,
    "board_orientation": "white",
    "stockfish_path": "",
}


class SettingsManager:
    def __init__(self, path=SETTINGS_FILE):
        self.path = path
        self.data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data.update({k: v for k, v in loaded.items() if k in DEFAULTS})
        except FileNotFoundError:
            log.info("settings.json tidak ditemukan, membuat dengan nilai default.")
            self.save()
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("Gagal membaca settings (%s), memakai default.", exc)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except OSError as exc:
            log.error("Gagal menyimpan settings: %s", exc)

    def get(self, key: str) -> Any:
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value: Any, autosave: bool = True) -> None:
        self.data[key] = value
        if autosave:
            self.save()
