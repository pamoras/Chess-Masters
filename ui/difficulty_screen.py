"""Layar pemilihan tingkat kesulitan AI (fungsional: disimpan ke settings.json)."""
from __future__ import annotations

import pygame

from core.constants import Colors
from core.difficulty import (DIFFICULTY_LEVELS, DIFFICULTY_ORDER, ELO_NOTE, MAX_DEPTH, MAX_ELO, MAX_MOVETIME,
                             elo_text)
from ui.components import (Button, get_font, draw_text, draw_glass_panel, draw_soft_shadow, lerp_color,
                           ease_out_cubic, ease_in_out, clamp, wrap_text)
from ui.screen_manager import Screen

LEVEL_COLORS = {
    "beginner": Colors.SUCCESS,
    "intermediate": Colors.ACCENT,
    "advanced": Colors.ORANGE,
    "expert": Colors.DANGER,
}


class DifficultyScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.enter_t = 0.0
        self.hover = {k: 0.0 for k in DIFFICULTY_ORDER}
        self.rects: dict[str, pygame.Rect] = {}
        self.back = Button("Kembali", lambda: self.app.go_to("main_menu"), font_size=19)
        self.selected = "intermediate"

    def on_enter(self):
        self.enter_t = 0.0
        self.selected = self.app.settings.get("ai_difficulty")
        if self.selected not in DIFFICULTY_LEVELS:
            self.selected = "intermediate"
        self.back.reset()

    # ---------------------------------------------------------------- input
    def _select(self, key):
        self.selected = key
        self.app.settings.set("ai_difficulty", key)

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            idx = DIFFICULTY_ORDER.index(self.selected)
            if event.key == pygame.K_ESCAPE:
                self.app.go_to("main_menu")
            elif event.key == pygame.K_RIGHT:
                self._select(DIFFICULTY_ORDER[min(idx + 1, 3)])
            elif event.key == pygame.K_LEFT:
                self._select(DIFFICULTY_ORDER[max(idx - 1, 0)])
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for key, rect in self.rects.items():
                if rect.collidepoint(event.pos):
                    self._select(key)
        self.back.handle_event(event)

    def update(self, dt):
        self.enter_t += dt
        mp = pygame.mouse.get_pos()
        for key in DIFFICULTY_ORDER:
            rect = self.rects.get(key)
            target = 1.0 if (rect and rect.collidepoint(mp)) else 0.0
            self.hover[key] += (target - self.hover[key]) * min(1.0, dt * 14)
        self.back.update(dt, mp)

    # ----------------------------------------------------------------- draw
    def _layout(self, size):
        w, h = size
        cw = min(w - 120, 1120)
        gap = 20
        card_w = (cw - 3 * gap) // 4
        top = 215
        card_h = min(380, h - top - 50)
        x0 = (w - cw) // 2
        for i, key in enumerate(DIFFICULTY_ORDER):
            self.rects[key] = pygame.Rect(x0 + i * (card_w + gap), top, card_w, card_h)
        self.back.set_rect(pygame.Rect(max(40, x0), 40, 130, 44))

    def draw(self, surface):
        w, h = surface.get_size()
        self._layout((w, h))
        intro = ease_out_cubic(clamp(self.enter_t / 0.45))
        self.back.draw(surface, alpha=intro)
        draw_text(surface, "Difficulty", get_font(44, True), Colors.TEXT_PRIMARY, (w // 2, 118), anchor="center",
                  alpha=255 * intro)
        draw_text(surface, "Pilih kekuatan lawan AI. Pilihan disimpan otomatis.", get_font(18),
                  Colors.TEXT_SECONDARY, (w // 2, 164), anchor="center", alpha=255 * intro)
        for i, key in enumerate(DIFFICULTY_ORDER):
            p = ease_out_cubic(clamp((self.enter_t - 0.08 * i - 0.05) / 0.4))
            self._draw_card(surface, key, p)
        note_y = max(r.bottom for r in self.rects.values()) + 22
        draw_text(surface, ELO_NOTE, get_font(13), Colors.TEXT_SECONDARY, (w // 2, note_y), anchor="center",
                  alpha=255 * intro)

    def _draw_card(self, surface, key, p):
        lv = DIFFICULTY_LEVELS[key]
        color = LEVEL_COLORS[key]
        hov = ease_in_out(self.hover[key])
        selected = key == self.selected
        rect = self.rects[key].copy()
        rect.y += int(-8 * hov + (1 - p) * 30)

        draw_soft_shadow(surface, rect, radius=22, spread=16, alpha=int(70 * p))
        draw_glass_panel(surface, rect, radius=22, fill=lerp_color(Colors.SECONDARY_BG, Colors.PANEL_HOVER, hov),
                         fill_alpha=int(225 * p), border=color if selected else (255, 255, 255),
                         border_alpha=int(255 * p) if selected else int((30 + 120 * hov) * p),
                         border_width=2 if selected else 1)
        pad = 22
        strip = pygame.Rect(rect.x + pad, rect.y + 22, 36, 5)
        pygame.draw.rect(surface, color, strip, border_radius=3)
        draw_text(surface, lv["label"], get_font(26, True), Colors.TEXT_PRIMARY, (rect.x + pad, rect.y + 38), alpha=255 * p)

        if selected:
            badge = pygame.Rect(0, 0, 58, 22)
            badge.topright = (rect.right - pad, rect.y + 10)
            pygame.draw.rect(surface, color, badge, border_radius=12)
            draw_text(surface, "Aktif", get_font(13, True), Colors.BACKGROUND, badge.center, anchor="center")

        y = rect.y + 84
        for line in wrap_text(lv["description"], get_font(15), rect.w - pad * 2):
            draw_text(surface, line, get_font(15), Colors.TEXT_SECONDARY, (rect.x + pad, y), alpha=255 * p)
            y += 21

        stats = [
            ("Perkiraan kekuatan", elo_text(lv), lv["elo"] / MAX_ELO),
            ("Depth", str(lv["depth"]), lv["depth"] / MAX_DEPTH),
            ("Waktu analisis", f'{lv["movetime"]:g} s', lv["movetime"] / MAX_MOVETIME),
        ]
        sy = rect.bottom - 3 * 48 - 14
        for label, value, ratio in stats:
            draw_text(surface, label, get_font(14), Colors.TEXT_SECONDARY, (rect.x + pad, sy), alpha=255 * p)
            draw_text(surface, value, get_font(14, True), Colors.TEXT_PRIMARY, (rect.right - pad, sy),
                      anchor="topright", alpha=255 * p)
            bar = pygame.Rect(rect.x + pad, sy + 24, rect.w - pad * 2, 6)
            pygame.draw.rect(surface, (45, 52, 72), bar, border_radius=3)
            fill = bar.copy()
            fill.w = max(6, int(bar.w * clamp(ratio) * p))
            pygame.draw.rect(surface, color, fill, border_radius=3)
            sy += 48
