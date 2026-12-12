"""Layar sementara Tahap 1: memverifikasi window, font, FPS, dan resize."""
import math
import pygame

from core.constants import Colors, APP_NAME, APP_VERSION
from ui.screen_manager import Screen


class SplashScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self._build_fonts()

    def _build_fonts(self):
        self.title_font = pygame.font.SysFont("segoeui,helveticaneue,arial", 64, bold=True)
        self.sub_font = pygame.font.SysFont("segoeui,helveticaneue,arial", 22)
        self.small_font = pygame.font.SysFont("consolas,menlo,monospace", 16)

    def update(self, dt):
        self.t += dt

    def draw(self, surface):
        w, h = surface.get_size()
        surface.fill(Colors.BACKGROUND)

        # panel sekunder
        panel = pygame.Rect(0, 0, min(720, w - 80), 300)
        panel.center = (w // 2, h // 2)
        pygame.draw.rect(surface, Colors.SECONDARY_BG, panel, border_radius=24)
        pygame.draw.rect(surface, Colors.ACCENT, panel, width=2, border_radius=24)

        # judul dengan efek pulse halus
        pulse = 0.5 + 0.5 * math.sin(self.t * 2.0)
        color = tuple(int(Colors.ACCENT[i] * (0.85 + 0.15 * pulse)) for i in range(3))
        title = self.title_font.render(APP_NAME, True, color)
        surface.blit(title, title.get_rect(center=(w // 2, panel.y + 90)))

        sub = self.sub_font.render("Tahap 1 selesai: window & konfigurasi siap", True, Colors.TEXT_PRIMARY)
        surface.blit(sub, sub.get_rect(center=(w // 2, panel.y + 160)))

        hint = self.sub_font.render("F11 fullscreen  |  ESC keluar", True, Colors.TEXT_SECONDARY)
        surface.blit(hint, hint.get_rect(center=(w // 2, panel.y + 205)))

        info = self.small_font.render(
            f"v{APP_VERSION}  |  {w}x{h}  |  {self.app.clock.get_fps():.0f} FPS", True, Colors.SUCCESS)
        surface.blit(info, info.get_rect(center=(w // 2, panel.y + 255)))

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.quit()
