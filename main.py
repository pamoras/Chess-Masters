"""ChessMaster AI - entry point."""
import logging
import os
import sys
from pathlib import Path

# Pastikan import relatif terhadap folder proyek berfungsi dari mana pun dijalankan.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame

from animations.effects import AnimatedBackground
from animations.transition import FadeTransition
from core.ai_engine import EngineManager
from core.constants import APP_NAME, FPS, MIN_RESOLUTION
from core.settings_manager import SettingsManager
from ui.difficulty_screen import DifficultyScreen
from ui.engine_setup_screen import EngineSetupScreen
from ui.game_screen import GameScreen
from ui.local_setup_screen import LocalSetupScreen
from ui.main_menu import MainMenu
from ui.placeholder_screen import PlaceholderScreen
from ui.play_setup_screen import PlaySetupScreen
from ui.screen_manager import ScreenManager

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("chessmaster")

INPUT_EVENTS = (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.KEYDOWN)


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(APP_NAME)
        self.settings = SettingsManager()
        self.clock = pygame.time.Clock()
        self.running = True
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
        s.register("history", PlaceholderScreen(
            self, "Game History", "Riwayat permainan dengan SQLite dibangun di Tahap 7.", "SEGERA HADIR"))
        s.register("settings", PlaceholderScreen(
            self, "Settings", "Layar pengaturan lengkap dibangun di Tahap 7.", "SEGERA HADIR"))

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
        return pygame.display.set_mode(res, pygame.RESIZABLE)

    def _on_display_changed(self) -> None:
        size = self.screen.get_size()
        self.background.resize(size)
        self.screens.on_resize(size)

    def toggle_fullscreen(self) -> None:
        self.settings.set("fullscreen", not self.settings.get("fullscreen"))
        self.screen = self._create_display()
        self._on_display_changed()

    def quit(self) -> None:
        self.running = False

    # ---------- main loop ----------
    def frame(self, dt: float) -> None:
        """Satu frame: input -> update -> draw. Dipisah agar bisa diuji."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                self.toggle_fullscreen()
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
        self.engines.shutdown()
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
