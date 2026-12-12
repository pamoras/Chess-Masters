"""Layar sementara untuk fitur yang dibangun pada tahap berikutnya."""
from __future__ import annotations

import pygame

from core.constants import Colors
from ui.components import Button, get_font, draw_text, draw_glass_panel, ease_out_cubic, clamp, wrap_text
from ui.screen_manager import Screen


class PlaceholderScreen(Screen):
    def __init__(self, app, title: str, message: str, stage: str):
        super().__init__(app)
        self.title, self.message, self.stage = title, message, stage
        self.enter_t = 0.0
        self.back = Button("Kembali", lambda: self.app.go_to("main_menu"), primary=True, font_size=20)

    def on_enter(self):
        self.enter_t = 0.0
        self.back.reset()

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.go_to("main_menu")
        self.back.handle_event(event)

    def update(self, dt):
        self.enter_t += dt
        self.back.update(dt, pygame.mouse.get_pos())

    def draw(self, surface):
        w, h = surface.get_size()
        p = ease_out_cubic(clamp(self.enter_t / 0.4))
        panel = pygame.Rect(0, 0, min(640, w - 80), 300)
        panel.center = (w // 2, h // 2 + int((1 - p) * 24))
        draw_glass_panel(surface, panel, fill_alpha=int(190 * p), border_alpha=int(40 * p))
        draw_text(surface, self.title, get_font(38, True), Colors.TEXT_PRIMARY, (panel.centerx, panel.y + 60),
                  anchor="center", alpha=255 * p)
        draw_text(surface, self.stage, get_font(16, True), Colors.ACCENT, (panel.centerx, panel.y + 104),
                  anchor="center", alpha=255 * p)
        y = panel.y + 140
        for line in wrap_text(self.message, get_font(18), panel.w - 80):
            draw_text(surface, line, get_font(18), Colors.TEXT_SECONDARY, (panel.centerx, y), anchor="center",
                      alpha=255 * p)
            y += 26
        self.back.set_rect(pygame.Rect(panel.centerx - 100, panel.bottom - 76, 200, 50))
        self.back.draw(surface, alpha=p)
