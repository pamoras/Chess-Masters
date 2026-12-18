"""Halaman utama ChessMaster AI."""
from __future__ import annotations

import math

import pygame

from animations.effects import PieceArt, make_glow
from core.constants import Colors, APP_VERSION, APP_STAGE
from ui.components import (Button, get_font, draw_text, ease_out_cubic, clamp)
from ui.screen_manager import Screen


class MainMenu(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.enter_t = 0.0
        self.focus = -1
        self.art = PieceArt()
        go = self.app.go_to
        self.buttons = [
            Button("Play vs AI", lambda: go("play_setup"), primary=True),
            Button("Local Multiplayer", lambda: go("local_setup")),
            Button("Difficulty", lambda: go("difficulty")),
            Button("Game History", lambda: go("history")),
            Button("Settings", lambda: self.app.open_settings("main_menu")),
            Button("Exit", self.app.quit_with_fade),
        ]
        self._layout_size = None

    # ------------------------------------------------------------ lifecycle
    def on_enter(self):
        self.enter_t = 0.0
        self.focus = -1
        for b in self.buttons:
            b.reset()

    # --------------------------------------------------------------- layout
    def _layout(self, size):
        if size == self._layout_size:
            return
        self._layout_size = size
        w, h = size
        self.col_x = max(56, int(w * 0.07))
        self.col_w = 360 if w >= 1100 else 320
        btn_h, gap, logo_h, logo_gap = 54, 14, 110, 34
        total = logo_h + logo_gap + len(self.buttons) * btn_h + (len(self.buttons) - 1) * gap
        top = max(24, (h - total) // 2)
        self.logo_y = top
        y = top + logo_h + logo_gap
        for b in self.buttons:
            b.set_rect(pygame.Rect(self.col_x, y, self.col_w, btn_h))
            y += btn_h + gap
        left = self.col_x + self.col_w + 40
        self.stage = pygame.Rect(left, 0, max(200, w - left - 40), h)

    def on_resize(self, size):
        self._layout_size = None

    # ---------------------------------------------------------------- input
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.focus = -1
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_DOWN:
                self.focus = (self.focus + 1) % len(self.buttons)
            elif event.key == pygame.K_UP:
                self.focus = (self.focus - 1) % len(self.buttons)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.focus >= 0:
                self.buttons[self.focus].activate()
        for b in self.buttons:
            b.handle_event(event)

    # --------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        self.enter_t += dt
        mp = pygame.mouse.get_pos()
        for i, b in enumerate(self.buttons):
            b.focused = (i == self.focus)
            b.update(dt, mp)

    # ----------------------------------------------------------------- draw
    def draw(self, surface):
        self._layout(surface.get_size())
        self._draw_pieces(surface)
        self._draw_logo(surface)
        for i, b in enumerate(self.buttons):
            p = ease_out_cubic(clamp((self.enter_t - 0.10 - i * 0.07) / 0.40))
            b.draw(surface, alpha=p, offset=(int((1 - p) * -36), 0))
        w, h = surface.get_size()
        draw_text(surface, f"v{APP_VERSION} \u00b7 {APP_STAGE}", get_font(14), Colors.TEXT_SECONDARY, (self.col_x, h - 30))
        draw_text(surface, "Panah atas/bawah + Enter untuk navigasi", get_font(14), Colors.TEXT_SECONDARY,
                  (w - 40, h - 30), anchor="topright")

    def _draw_logo(self, surface):
        p = ease_out_cubic(clamp(self.enter_t / 0.5))
        x, y = self.col_x, self.logo_y + int((1 - p) * -14)
        # emblem
        emblem = pygame.Rect(x, y, 56, 56)
        pygame.draw.rect(surface, Colors.SECONDARY_BG, emblem, border_radius=16)
        pygame.draw.rect(surface, Colors.ACCENT, emblem, width=2, border_radius=16)
        pawn = self.art.get("pawn", "ivory", 38)
        pawn.set_alpha(int(255 * p))
        surface.blit(pawn, pawn.get_rect(center=emblem.center))
        # nama
        f1, f2 = get_font(42, True), get_font(42, True)
        r1 = draw_text(surface, "ChessMaster", f1, Colors.TEXT_PRIMARY, (x + 72, y - 6), alpha=255 * p)
        draw_text(surface, " AI", f2, Colors.ACCENT, (r1.right, y - 6), alpha=255 * p)
        draw_text(surface, "Premium offline chess experience", get_font(16), Colors.TEXT_SECONDARY,
                  (x + 74, y + 40), alpha=255 * p)
        pygame.draw.line(surface, (*Colors.ACCENT,), (x, y + 86), (x + int(90 * p), y + 86), 3)

    def _draw_pieces(self, surface):
        w, h = surface.get_size()
        sr = self.stage
        cx = sr.centerx
        floor = int(h * 0.80)
        intro = ease_out_cubic(clamp((self.enter_t - 0.15) / 0.9))
        king_h = int(min(h * 0.58, sr.w * 0.62, 500))
        mx, my = pygame.mouse.get_pos()
        px = (mx - w / 2) / max(1, w)

        glow = make_glow(int(king_h * 1.15), Colors.ACCENT, 70)
        surface.blit(glow, glow.get_rect(center=(cx, floor - king_h // 2)))

        # (jenis, warna, tinggi, offset x, kedalaman, fase)
        layout = [
            ("rook", "slate", int(king_h * 0.62), -king_h * 0.46, 0.55, 1.3),
            ("pawn", "ivory", int(king_h * 0.46), king_h * 0.44, 0.65, 2.4),
            ("king", "ivory", king_h, 0.0, 1.0, 0.0),
        ]
        for kind, color, ph, dx, depth, phase in layout:
            sprite = self.art.get(kind, color, ph)
            bob = math.sin(self.t * 1.15 + phase) * 9 * depth
            lift = 26 * depth
            x = cx + dx + px * 22 * depth
            base_y = floor - (1 - depth) * 26
            # bayangan di lantai
            sh_w = int(sprite.get_width() * 0.95 * (1 - bob / 140))
            shadow = pygame.Surface((sh_w, int(sh_w * 0.22)), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, int(95 * intro)), shadow.get_rect())
            surface.blit(shadow, shadow.get_rect(center=(int(x), int(base_y + 6))))
            sprite.set_alpha(int(255 * intro))
            rect = sprite.get_rect(midbottom=(int(x), int(base_y - lift - bob + (1 - intro) * 50)))
            surface.blit(sprite, rect)
