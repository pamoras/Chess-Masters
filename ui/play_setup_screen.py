"""Pengaturan sebelum Play vs AI: pilih warna, tingkat kesulitan, dan cek engine Stockfish."""
from __future__ import annotations

import chess
import pygame

from core.ai_engine import EngineProbe
from core.constants import Colors
from core.difficulty import DIFFICULTY_LEVELS, DIFFICULTY_ORDER, elo_text
from core.game_state import GameMode
from ui.chess_board import PieceSet
from ui.components import (Button, clamp, draw_glass_panel, draw_soft_shadow, draw_text, ease_in_out,
                           ease_out_cubic, get_font, lerp_color)
from ui.difficulty_screen import LEVEL_COLORS
from ui.screen_manager import Screen

SIDES = [("white", "White"), ("black", "Black"), ("random", "Random")]


class PlaySetupScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.side = "white"
        self.probe = EngineProbe()
        self.enter_t = 0.0
        self.pieces = PieceSet(app.settings.get("piece_theme"))
        self.side_rects: dict[str, pygame.Rect] = {}
        self.diff_rects: dict[str, pygame.Rect] = {}
        self.hover: dict[str, float] = {}
        self.btn_start = Button("Start Game", self._start, primary=True, font_size=21)
        self.btn_back = Button("Back", lambda: self.app.go_to("main_menu"), font_size=19)
        self.btn_cfg = Button("Configure Engine", self._configure, font_size=16)
        self._buttons = [self.btn_start, self.btn_back, self.btn_cfg]

    def on_enter(self):
        self.enter_t = 0.0
        self.probe.start(self.app.settings.get("stockfish_path") or "")
        for b in self._buttons:
            b.reset()

    def on_settings_changed(self):
        self.pieces = PieceSet(self.app.settings.get("piece_theme"))

    # ------------------------------------------------------------- actions
    @property
    def can_start(self) -> bool:
        return self.probe.state == "ok"

    def _start(self):
        if self.can_start:
            self.app.start_game(GameMode.AI, side=self.side)

    def _configure(self):
        def setup():
            self.app.screens.screens["engine_setup"].return_to = "play_setup"
        self.app.go_to("engine_setup", setup=setup)

    def _set_difficulty(self, key):
        self.app.settings.set("ai_difficulty", key)

    # -------------------------------------------------------------- events
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.app.go_to("main_menu")
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._start()
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for key, r in self.side_rects.items():
                if r.collidepoint(event.pos):
                    self.side = key
            for key, r in self.diff_rects.items():
                if r.collidepoint(event.pos):
                    self._set_difficulty(key)
        for b in self._buttons:
            b.handle_event(event)

    def update(self, dt):
        self.enter_t += dt
        mp = pygame.mouse.get_pos()
        self.btn_start.enabled = self.can_start
        for b in self._buttons:
            b.update(dt, mp)
        for key, r in list(self.side_rects.items()) + list(self.diff_rects.items()):
            target = 1.0 if r.collidepoint(mp) else 0.0
            self.hover[key] = self.hover.get(key, 0.0) + (target - self.hover.get(key, 0.0)) * min(1.0, dt * 14)

    # ---------------------------------------------------------------- draw
    def draw(self, surface):
        w, h = surface.get_size()
        p = ease_out_cubic(clamp(self.enter_t / 0.4))
        panel = pygame.Rect(0, 0, min(860, w - 60), min(600, h - 30))
        panel.center = (w // 2, h // 2 + int((1 - p) * 20))
        draw_soft_shadow(surface, panel, radius=26, spread=24, alpha=int(110 * p))
        draw_glass_panel(surface, panel, radius=26, fill=Colors.SECONDARY_BG, fill_alpha=int(235 * p), border_alpha=int(40 * p))
        x, iw = panel.x + 40, panel.w - 80
        draw_text(surface, "Play vs AI", get_font(36, True), Colors.TEXT_PRIMARY, (x, panel.y + 28), alpha=255 * p)
        draw_text(surface, "Atur permainanmu melawan Stockfish.", get_font(16), Colors.TEXT_SECONDARY,
                  (x, panel.y + 74), alpha=255 * p)

        # --- pilih warna
        y = panel.y + 112
        draw_text(surface, "PLAY AS", get_font(13, True), Colors.ACCENT, (x, y))
        cw = (iw - 2 * 14) // 3
        for i, (key, label) in enumerate(SIDES):
            r = pygame.Rect(x + i * (cw + 14), y + 24, cw, 112)
            self.side_rects[key] = r
            self._draw_side_card(surface, r, key, label, p)

        # --- kesulitan
        y = r.bottom + 28
        draw_text(surface, "DIFFICULTY", get_font(13, True), Colors.ACCENT, (x, y))
        pw = (iw - 3 * 10) // 4
        current = self.app.settings.get("ai_difficulty")
        for i, key in enumerate(DIFFICULTY_ORDER):
            pr = pygame.Rect(x + i * (pw + 10), y + 24, pw, 44)
            self.diff_rects[key] = pr
            self._draw_pill(surface, pr, key, key == current, p)
        lv = DIFFICULTY_LEVELS.get(current, DIFFICULTY_LEVELS["intermediate"])
        info = f'{lv["description"]}  Perkiraan kekuatan {elo_text(lv)}.'
        from ui.components import wrap_text
        for i, line in enumerate(wrap_text(info, get_font(14), iw)[:2]):
            draw_text(surface, line, get_font(14), Colors.TEXT_SECONDARY, (x, y + 78 + i * 19), alpha=255 * p)

        # --- status engine
        ey = y + 78 + 2 * 19 + 18
        st = self.probe.state
        color = {"ok": Colors.SUCCESS, "checking": Colors.ACCENT}.get(st, Colors.DANGER)
        pygame.draw.circle(surface, color, (x + 7, ey + 14), 7)
        label = {"ok": self.probe.name or "Stockfish siap", "checking": "Memeriksa Stockfish...",
                 "missing": "Stockfish tidak ditemukan", "error": "Stockfish bermasalah"}.get(st, "")
        draw_text(surface, label, get_font(17, True), color, (x + 24, ey + 3))
        if st in ("missing", "error"):
            draw_text(surface, self.probe.message if st == "error" else "Pasang atau tunjukkan lokasinya lewat Configure Engine.",
                      get_font(14), Colors.TEXT_SECONDARY, (x + 24, ey + 28))
        self.btn_cfg.set_rect(pygame.Rect(panel.right - 40 - 190, ey, 190, 40))
        self.btn_cfg.draw(surface, alpha=p)

        by = panel.bottom - 28 - 54
        self.btn_back.set_rect(pygame.Rect(x, by, 150, 54))
        self.btn_start.set_rect(pygame.Rect(panel.right - 40 - 240, by, 240, 54))
        self.btn_back.draw(surface, alpha=p)
        self.btn_start.draw(surface, alpha=p)

    def _draw_side_card(self, surface, r, key, label, p):
        hov = ease_in_out(self.hover.get(key, 0.0))
        sel = key == self.side
        rr = r.move(0, int(-4 * hov))
        draw_glass_panel(surface, rr, radius=18, fill=lerp_color((30, 37, 54), Colors.PANEL_HOVER, hov), fill_alpha=int(240 * p),
                         border=Colors.ACCENT if sel else (255, 255, 255), border_alpha=int(255 * p) if sel else int((30 + 90 * hov) * p),
                         border_width=2 if sel else 1)
        cx, cy = rr.centerx, rr.y + 48
        if key == "random":
            wk = self.pieces.get(chess.Piece(chess.KING, chess.WHITE), 56)
            bk = self.pieces.get(chess.Piece(chess.KING, chess.BLACK), 56)
            surface.blit(wk, wk.get_rect(center=(cx - 18, cy)))
            surface.blit(bk, bk.get_rect(center=(cx + 18, cy)))
        else:
            king = self.pieces.get(chess.Piece(chess.KING, chess.WHITE if key == "white" else chess.BLACK), 64)
            surface.blit(king, king.get_rect(center=(cx, cy)))
        draw_text(surface, label, get_font(19, True), Colors.ACCENT if sel else Colors.TEXT_PRIMARY, (cx, rr.bottom - 24), anchor="center")

    def _draw_pill(self, surface, r, key, selected, p):
        hov = ease_in_out(self.hover.get(key, 0.0))
        color = LEVEL_COLORS[key]
        pygame.draw.rect(surface, color if selected else lerp_color((30, 37, 54), Colors.PANEL_HOVER, hov), r, border_radius=22)
        pygame.draw.rect(surface, color if selected else lerp_color((70, 80, 104), color, hov), r, width=2, border_radius=22)
        draw_text(surface, DIFFICULTY_LEVELS[key]["label"], get_font(17, True),
                  Colors.BACKGROUND if selected else Colors.TEXT_PRIMARY, r.center, anchor="center")
