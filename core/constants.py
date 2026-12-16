"""Konstanta global ChessMaster AI: warna, ukuran, dan nilai default."""
from pathlib import Path

APP_NAME = "ChessMaster AI"
APP_VERSION = "0.6.0"
APP_STAGE = "Tahap 6"

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
CONFIG_DIR = BASE_DIR / "config"
SETTINGS_FILE = CONFIG_DIR / "settings.json"

FPS = 60
MIN_RESOLUTION = (1000, 640)
DEFAULT_RESOLUTION = (1280, 800)
AVAILABLE_RESOLUTIONS = [(1000, 640), (1280, 800), (1366, 768), (1600, 900), (1920, 1080)]


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


class Colors:
    BACKGROUND = hex_to_rgb("#10131C")
    SECONDARY_BG = hex_to_rgb("#191F2D")
    BOARD_LIGHT = hex_to_rgb("#E8DCC8")
    BOARD_DARK = hex_to_rgb("#789078")
    ACCENT = hex_to_rgb("#D6AD60")
    TEXT_PRIMARY = hex_to_rgb("#F4F4F5")
    TEXT_SECONDARY = hex_to_rgb("#9CA3AF")
    SUCCESS = hex_to_rgb("#4CAF83")
    DANGER = hex_to_rgb("#E56B6F")
    ACCENT_LIGHT = hex_to_rgb("#E8C57F")
    ORANGE = hex_to_rgb("#E89A5C")
    PANEL_HOVER = hex_to_rgb("#232B3F")


BOARD_THEMES = {
    "classic": {"light": hex_to_rgb("#E8DCC8"), "dark": hex_to_rgb("#789078")},
    "midnight": {"light": hex_to_rgb("#B8C4D6"), "dark": hex_to_rgb("#4A5D7E")},
    "walnut": {"light": hex_to_rgb("#E3CBA8"), "dark": hex_to_rgb("#9A6B47")},
}
PIECE_THEMES = ["cburnett", "chessnut"]
