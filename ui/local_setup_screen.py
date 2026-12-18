"""Setup Local Multiplayer (dua pemain, satu komputer) dan Practice Mode (latihan bebas)."""
from __future__ import annotations

import chess
import pygame

from core.chess_rules import validate_fen
from core.constants import Colors
from core.game_state import GameMode
from ui.chess_board import PieceSet
from ui.components import (Button, TextInput, Toggle, clamp, draw_glass_panel, draw_soft_shadow, draw_text,
                           ease_in_out, ease_out_cubic, get_font, lerp_color, wrap_text)
from ui.screen_manager import Screen

MODES = [
    (GameMode.LOCAL, "Two Players", "Dua pemain bergantian di satu komputer."),
    (GameMode.PRACTICE, "Practice Mode", "Berlatih bebas dengan bantuan visual."),
]
PRACTICE_POINTS = [
    "Langkah legal selalu ditandai; arahkan kursor ke tujuan untuk melihat notasinya (mis. Nf3, exd5+).",
    "Undo/Redo tanpa batas dan Restart kapan saja. Tidak ada jam.",
    "Info skak/skakmat jelas. Hint tersedia bila Stockfish terpasang.",
]


class LocalSetupScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.mode = GameMode.LOCAL
        self.enter_t = 0.0
        self.pieces = PieceSet(app.settings.get("piece_theme"))
        self.mode_rects: dict[str, pygame.Rect] = {}
        self.hover: dict[str, float] = {}
        self.name1 = TextInput(placeholder="Player 1", max_len=16, on_submit=self._start)
        self.name2 = TextInput(placeholder="Player 2", max_len=16, on_submit=self._start)
        self.fen = TextInput(placeholder="Opsional: tempel FEN posisi awal (kosong = posisi standar)",
                             font_size=15, max_len=120, on_submit=self._start)
        self.flip = Toggle("Auto-flip board", False, "Papan berputar menghadap pemain yang sedang giliran.")
        self.btn_start = Button("Start Game", self._start, primary=True, font_size=21)
        self.btn_back = Button("Back", lambda: self.app.go_to("main_menu"), font_size=19)
        self._buttons = [self.btn_start, self.btn_back]
        self.fen_state = (True, "", None)

    def on_enter(self):
        self.enter_t = 0.0
        s = self.app.settings
        p1 = s.get("player_name")
        self.name1.set_text(p1 if p1 and p1 != "Player" else "Player 1")
        self.name2.set_text(s.get("player2_name") or "Player 2")
        self.flip.set(bool(s.get("auto_flip")))
        self.fen.set_text("")
        for w in (self.name1, self.name2, self.fen):
            w.focus(False)
        for b in self._buttons:
            b.reset()

    def on_settings_changed(self):
        self.pieces = PieceSet(self.app.settings.get("piece_theme"))

    # ------------------------------------------------------------- actions
    @property
    def can_start(self) -> bool:
        return self.mode == GameMode.LOCAL or self.fen_state[0]

    def _active_inputs(self):
        return [self.name1, self.name2] if self.mode == GameMode.LOCAL else [self.fen]

    def _start(self):
        if not self.can_start:
            return
        s = self.app.settings
        if self.mode == GameMode.LOCAL:
            n1 = self.name1.text.strip() or "Player 1"
            n2 = self.name2.text.strip() or "Player 2"
            if n1 != "Player 1":
                s.set("player_name", n1)
            s.set("player2_name", n2)
            s.set("auto_flip", self.flip.value)
            self.app.start_game(GameMode.LOCAL, white=n1, black=n2, auto_flip=self.flip.value)
        else:
            self.app.start_game(GameMode.PRACTICE, fen=self.fen_state[2])

    def _set_mode(self, mode):
        if mode != self.mode:
            self.mode = mode
            for w in (self.name1, self.name2, self.fen):
                w.focus(False)

    # -------------------------------------------------------------- events
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            inputs = self._active_inputs()
            idx = next((i for i, w in enumerate(inputs) if w.focused), -1)
            shift = event.mod & pygame.KMOD_SHIFT
            for w in inputs:
                w.focus(False)
            inputs[(idx + (-1 if shift else 1)) % len(inputs)].focus(True)
            return
        consumed = False
        for w in self._active_inputs():
            consumed = w.handle_event(event) or consumed
        if consumed:
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if any(w.focused for w in self._active_inputs()):
                for w in self._active_inputs():
                    w.focus(False)
            else:
                self.app.go_to("main_menu")
            return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for key, r in self.mode_rects.items():
                if r.collidepoint(event.pos):
                    self._set_mode(key)
        if self.mode == GameMode.LOCAL:
            self.flip.handle_event(event)
        for b in self._buttons:
            b.handle_event(event)

    def update(self, dt):
        self.enter_t += dt
        mp = pygame.mouse.get_pos()
        for w in self._active_inputs():
            w.update(dt)
        self.flip.update(dt, mp)
        self.fen_state = validate_fen(self.fen.text) if self.mode == GameMode.PRACTICE else (True, "", None)
        self.btn_start.enabled = self.can_start
        for b in self._buttons:
            b.update(dt, mp)
        for key, r in self.mode_rects.items():
            t = 1.0 if r.collidepoint(mp) else 0.0
            self.hover[key] = self.hover.get(key, 0.0) + (t - self.hover.get(key, 0.0)) * min(1.0, dt * 14)

    # ---------------------------------------------------------------- draw
    def draw(self, surface):
        w, h = surface.get_size()
        p = ease_out_cubic(clamp(self.enter_t / 0.4))
        panel = pygame.Rect(0, 0, min(860, w - 60), min(600, h - 30))
        panel.center = (w // 2, h // 2 + int((1 - p) * 20))
        draw_soft_shadow(surface, panel, radius=26, spread=24, alpha=int(110 * p))
        draw_glass_panel(surface, panel, radius=26, fill=Colors.SECONDARY_BG, fill_alpha=int(235 * p), border_alpha=int(40 * p))
        x, iw = panel.x + 40, panel.w - 80
        draw_text(surface, "Local Games", get_font(36, True), Colors.TEXT_PRIMARY, (x, panel.y + 28), alpha=255 * p)
        draw_text(surface, "Bermain berdua atau berlatih sendiri, tanpa internet.", get_font(16),
                  Colors.TEXT_SECONDARY, (x, panel.y + 74), alpha=255 * p)

        y = panel.y + 112
        cw = (iw - 14) // 2
        for i, (key, title, desc) in enumerate(MODES):
            r = pygame.Rect(x + i * (cw + 14), y, cw, 96)
            self.mode_rects[key] = r
            self._draw_mode_card(surface, r, key, title, desc, p)
        y += 96 + 26

        if self.mode == GameMode.LOCAL:
            half = (iw - 16) // 2
            for i, (inp, label, color) in enumerate(((self.name1, "PLAYER 1  \u00b7  WHITE", chess.WHITE),
                                                      (self.name2, "PLAYER 2  \u00b7  BLACK", chess.BLACK))):
                bx = x + i * (half + 16)
                draw_text(surface, label, get_font(13, True), Colors.ACCENT, (bx, y))
                inp.rect = pygame.Rect(bx, y + 24, half, 46)
                inp.draw(surface)
            y += 24 + 46 + 22
            self.flip.rect = pygame.Rect(x, y, iw, 58)
            self.flip.draw(surface)
        else:
            for i, line in enumerate(PRACTICE_POINTS):
                pygame.draw.circle(surface, Colors.ACCENT, (x + 6, y + 10 + i * 24), 3)
                draw_text(surface, wrap_text(line, get_font(15), iw - 24)[0], get_font(15), Colors.TEXT_SECONDARY,
                          (x + 20, y + i * 24), alpha=255 * p)
            y += 3 * 24 + 16
            draw_text(surface, "POSISI AWAL (FEN, OPSIONAL)", get_font(13, True), Colors.ACCENT, (x, y))
            self.fen.rect = pygame.Rect(x, y + 24, iw, 46)
            self.fen.draw(surface)
            ok, msg, _ = self.fen_state
            draw_text(surface, msg, get_font(14), Colors.SUCCESS if ok else Colors.DANGER, (x + 2, y + 80))

        by = panel.bottom - 28 - 54
        self.btn_back.set_rect(pygame.Rect(x, by, 150, 54))
        self.btn_start.set_rect(pygame.Rect(panel.right - 40 - 240, by, 240, 54))
        self.btn_back.draw(surface, alpha=p)
        self.btn_start.draw(surface, alpha=p)

    def _draw_mode_card(self, surface, r, key, title, desc, p):
        hov = ease_in_out(self.hover.get(key, 0.0))
        sel = key == self.mode
        rr = r.move(0, int(-3 * hov))
        draw_glass_panel(surface, rr, radius=18, fill=lerp_color((30, 37, 54), Colors.PANEL_HOVER, hov), fill_alpha=int(240 * p),
                         border=Colors.ACCENT if sel else (255, 255, 255), border_alpha=int(255 * p) if sel else int((30 + 90 * hov) * p),
                         border_width=2 if sel else 1)
        cx, cy = rr.x + 52, rr.centery
        if key == GameMode.LOCAL:
            a = self.pieces.get(chess.Piece(chess.KING, chess.WHITE), 46)
            b = self.pieces.get(chess.Piece(chess.KING, chess.BLACK), 46)
            surface.blit(a, a.get_rect(center=(cx - 12, cy)))
            surface.blit(b, b.get_rect(center=(cx + 14, cy)))
        else:
            a = self.pieces.get(chess.Piece(chess.KNIGHT, chess.WHITE), 54)
            surface.blit(a, a.get_rect(center=(cx, cy)))
        tx = rr.x + 104
        draw_text(surface, title, get_font(20, True), Colors.ACCENT if sel else Colors.TEXT_PRIMARY, (tx, rr.y + 22))
        for i, line in enumerate(wrap_text(desc, get_font(14), rr.right - tx - 14)[:2]):
            draw_text(surface, line, get_font(14), Colors.TEXT_SECONDARY, (tx, rr.y + 52 + i * 19))
