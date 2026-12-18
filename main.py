"""ChessMaster AI - entry point."""
import logging
import os
import sqlite3
import sys
from pathlib import Path

# Pastikan import relatif terhadap folder proyek berfungsi dari mana pun dijalankan.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame

from animations.effects import AnimatedBackground
from animations.transition import FadeTransition
from audio.sound_manager import sfx
from core.ai_engine import EngineManager
from core.constants import APP_NAME, AVAILABLE_RESOLUTIONS, FPS, MIN_RESOLUTION
from core.settings_manager import SettingsManager
from database.db import Database
from database.game_repository import GameRepository
from ui.difficulty_screen import DifficultyScreen
from ui.engine_setup_screen import EngineSetupScreen
from ui.game_screen import GameScreen
from ui.history_screen import HistoryScreen
from ui.local_setup_screen import LocalSetupScreen
from ui.main_menu import MainMenu
from ui.play_setup_screen import PlaySetupScreen
from ui.review_screen import ReviewScreen
from ui.screen_manager import ScreenManager
from ui.settings_screen import SettingsScreen

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("chessmaster")

INPUT_EVENTS = (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.KEYDOWN)


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(APP_NAME)
        self.settings = SettingsManager()
        sfx.init(bool(self.settings.get("sound")))
        try:
            self.db = Database()
            self.repo = GameRepository(self.db)
        except (sqlite3.Error, OSError) as exc:        # game tetap bisa dimainkan tanpa riwayat
            log.error("Database tidak bisa dibuka (%s). Riwayat permainan dimatikan.", exc)
            self.db = self.repo = None
        self.clock = pygame.time.Clock()
        self.running = True
        self._resize_block = 0.0     # abaikan VIDEORESIZE basi sesaat setelah kita sendiri mengganti mode layar
        self.screen = self._create_display()
        self.background = AnimatedBackground(self.screen.get_size())
        self.transition = FadeTransition(0.22)
        self.engines = EngineManager(self.settings)
        self.screens = ScreenManager(self)
        self._register_screens()
        self.screens.switch("main_menu")

    def _register_screens(self):
        s = self.screens
        s.register("main_menu", MainMenu(self))
        s.register("difficulty", DifficultyScreen(self))
        s.register("play_setup", PlaySetupScreen(self))
        s.register("local_setup", LocalSetupScreen(self))
        s.register("engine_setup", EngineSetupScreen(self))
        s.register("game", GameScreen(self))
        s.register("history", HistoryScreen(self))
        s.register("review", ReviewScreen(self))
        s.register("settings", SettingsScreen(self))

    # ---------- navigasi ----------
    def go_to(self, name: str, setup=None) -> None:
        """Pindah layar dengan fade. `setup` dijalankan tepat saat layar diganti (layar gelap)."""
        def swap():
            if setup:
                setup()
            self.screens.switch(name)
        if self.settings.get("animation"):
            self.transition.start(swap)
        else:
            swap()

    def start_game(self, mode: str, **kwargs) -> None:
        self.go_to("game", setup=lambda: self.screens.screens["game"].configure(mode, **kwargs))

    def quit_with_fade(self) -> None:
        if self.settings.get("animation"):
            self.transition.start(self.quit)
        else:
            self.quit()

    # ---------- display ----------
    def _create_display(self) -> pygame.Surface:
        res = tuple(self.settings.get("resolution"))
        res = (max(res[0], MIN_RESOLUTION[0]), max(res[1], MIN_RESOLUTION[1]))
        if self.settings.get("fullscreen"):
            return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        surf = pygame.display.set_mode(res, pygame.RESIZABLE)
        if surf.get_size() != res:                       # sebagian driver baru menyesuaikan ukuran setelah keluar fullscreen
            surf = pygame.display.set_mode(res, pygame.RESIZABLE)
        return surf

    def _on_display_changed(self) -> None:
        self._resize_block = 0.4
        size = self.screen.get_size()
        self.background.resize(size)
        self.screens.on_resize(size)

    def set_fullscreen(self, value: bool) -> None:
        value = bool(value)
        if value == bool(self.settings.get("fullscreen")):
            return
        self.settings.set("fullscreen", value)
        self.screen = self._create_display()
        self._on_display_changed()

    def toggle_fullscreen(self) -> None:
        self.set_fullscreen(not self.settings.get("fullscreen"))

    def set_resolution(self, w: int, h: int) -> None:
        w, h = max(w, MIN_RESOLUTION[0]), max(h, MIN_RESOLUTION[1])
        self.settings.set("resolution", [w, h])
        if not self.settings.get("fullscreen"):
            self.screen = self._create_display()
            self._on_display_changed()

    def available_resolutions(self) -> list[tuple[int, int]]:
        """Resolusi preset yang muat di desktop (semua bila ukuran desktop tidak diketahui)."""
        try:
            dw, dh = max(pygame.display.get_desktop_sizes(), key=lambda s: s[0] * s[1])
        except (pygame.error, ValueError):
            dw = dh = 0
        sizes = [r for r in AVAILABLE_RESOLUTIONS if not dw or (r[0] <= dw and r[1] <= dh)]
        return sizes or [AVAILABLE_RESOLUTIONS[0]]

    # ---------- pengaturan ----------
    def apply_settings(self) -> None:
        """Terapkan pengaturan yang baru berubah ke semua bagian yang sedang hidup."""
        sfx.set_enabled(bool(self.settings.get("sound")))
        self.transition.duration = 0.22
        for screen in self.screens.screens.values():
            hook = getattr(screen, "on_settings_changed", None)
            if hook:
                hook()

    def open_settings(self, origin: str) -> None:
        self.go_to("settings", setup=lambda: self.screens.screens["settings"].set_origin(origin))

    def quit(self) -> None:
        self.running = False

    # ---------- main loop ----------
    def frame(self, dt: float) -> None:
        """Satu frame: input -> update -> draw. Dipisah agar bisa diuji."""
        self._resize_block = max(0.0, self._resize_block - dt)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                self.toggle_fullscreen()
            elif event.type == pygame.VIDEORESIZE and self._resize_block > 0:
                continue
            elif event.type == pygame.VIDEORESIZE and not self.settings.get("fullscreen"):
                w = max(event.w, MIN_RESOLUTION[0])
                h = max(event.h, MIN_RESOLUTION[1])
                self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
                self.settings.set("resolution", [w, h])
                self._on_display_changed()
            elif event.type in INPUT_EVENTS and self.transition.blocking:
                continue  # abaikan input saat fade-out
            else:
                self.screens.handle_event(event)
        self.background.update(dt)
        self.transition.update(dt)
        self.screens.update(dt)
        self.background.draw(self.screen)
        self.screens.draw(self.screen)
        self.transition.draw(self.screen)
        pygame.display.flip()

    def run(self) -> None:
        while self.running:
            self.frame(self.clock.tick(FPS) / 1000.0)
        game = self.screens.screens.get("game")
        if game is not None:
            game._finalize_session()
        self.engines.shutdown()
        if self.db is not None:
            self.db.close()
        pygame.quit()


def warn_if_duplicate_install() -> None:
    """Salinan proyek bersarang (mis. hasil ekstrak zip ke dalam folder proyek) bisa membuat versi lama terjalankan."""
    here = Path(__file__).resolve().parent
    nested = here / "chessmaster_ai" / "main.py"
    if nested.exists():
        log.warning("Ditemukan salinan proyek bersarang di %s. Yang berjalan sekarang: %s. "
                    "Hapus salinan bersarang agar tidak tertukar.", nested.parent, here)


def main() -> None:
    warn_if_duplicate_install()
    App().run()


if __name__ == "__main__":
    main()
