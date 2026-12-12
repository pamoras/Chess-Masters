"""ChessMaster AI - entry point."""
import logging
import os
import sys

# Pastikan import relatif terhadap folder proyek berfungsi dari mana pun dijalankan.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame

from core.constants import APP_NAME, FPS, MIN_RESOLUTION, Colors
from core.settings_manager import SettingsManager
from ui.screen_manager import ScreenManager
from ui.splash_screen import SplashScreen

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("chessmaster")


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(APP_NAME)
        self.settings = SettingsManager()
        self.clock = pygame.time.Clock()
        self.running = True
        self.screen = self._create_display()
        self.screens = ScreenManager(self)
        self.screens.register("splash", SplashScreen(self))
        self.screens.switch("splash")

    # ---------- display ----------
    def _create_display(self) -> pygame.Surface:
        res = tuple(self.settings.get("resolution"))
        res = (max(res[0], MIN_RESOLUTION[0]), max(res[1], MIN_RESOLUTION[1]))
        if self.settings.get("fullscreen"):
            return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        return pygame.display.set_mode(res, pygame.RESIZABLE)

    def toggle_fullscreen(self) -> None:
        new_value = not self.settings.get("fullscreen")
        self.settings.set("fullscreen", new_value)
        self.screen = self._create_display()
        self.screens.on_resize(self.screen.get_size())

    def quit(self) -> None:
        self.running = False

    # ---------- main loop ----------
    def run(self) -> None:
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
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
                    self.screens.on_resize((w, h))
                else:
                    self.screens.handle_event(event)
            self.screens.update(dt)
            self.screens.draw(self.screen)
            pygame.display.flip()
        pygame.quit()


def main() -> None:
    App().run()


if __name__ == "__main__":
    main()
