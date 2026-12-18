"""Review: putar ulang permainan tersimpan langkah demi langkah (tombol, klik daftar langkah, keyboard, autoplay)."""
from __future__ import annotations

import logging

import chess
import pygame

from animations.piece_animation import build_move_animations
from audio.sound_manager import sfx
from core.constants import Colors
from core.export import export_pgn
from core.game_state import GameMode
from core.move_history import ply_cell, rows_from_sans
from database.game_repository import GameRecord, GameRepository, local_dt
from ui.chess_board import ChessBoard
from ui.components import (Button, clamp, draw_glass_panel, draw_soft_shadow, draw_text, ease_out_cubic, get_font,
                           lerp_color, wrap_text)
from ui.screen_manager import Screen

log = logging.getLogger(__name__)
PAD, ROW_H, AUTOPLAY_STEP = 20, 26, 0.9


class ReviewScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.rec: GameRecord | None = None
        self.game = None
        self.return_to = "history"
        self.board = ChessBoard(__import__("core.chess_game", fromlist=["ChessGame"]).ChessGame(), lambda m: None,
                                piece_theme=app.settings.get("piece_theme"), board_theme=app.settings.get("board_theme"))
        self.board.interactive = False
        self.enter_t = 0.0
        self.playing = False
        self._play_t = 0.0
        self.scroll = self.scroll_target = 0.0
        self.cell_rects: list[tuple[pygame.Rect, int]] = []
        self.message = ""
        self.message_t = 0.0
        self._layout_size = None
        self.btns = {
            "back": Button("Back", self._back, font_size=16),
            "first": Button("|<", lambda: self.goto(0), font_size=17),
            "prev": Button("<", lambda: self.step(-1), font_size=17),
            "play": Button("Play", self.toggle_play, font_size=16),
            "next": Button(">", lambda: self.step(1), font_size=17),
            "last": Button(">|", lambda: self.goto(len(self.rec.moves_uci)) if self.rec else None, font_size=17),
            "flip": Button("Flip Board", self.board.flip, font_size=16),
            "export": Button("Export PGN", self.export, font_size=16),
            "continue": Button("Continue Game", self.continue_game, primary=True, font_size=18),
        }

    # ------------------------------------------------------------------ data
    def load(self, rec: GameRecord, return_to: str = "history") -> None:
        full = GameRepository.to_game(rec)                       # ValueError bila data rusak
        self.rec, self.return_to = rec, return_to
        self.board.game = self.game = full
        self.board.cancel_all()
        self.board.animator.clear()
        self.board.hidden_squares = set()
        self.board.set_themes(self.app.settings.get("piece_theme"), self.app.settings.get("board_theme"))
        if rec.mode == GameMode.AI and rec.human_color == "black":
            self.board.flipped = True
        else:
            self.board.flipped = self.app.settings.get("board_orientation") == "black"
        self.playing = False
        self.message = ""
        self.scroll = self.scroll_target = 0.0
        self._layout_size = None
        self._scroll_to_ply()

    @property
    def ply(self) -> int:
        return len(self.game.history) if self.game else 0

    @property
    def total(self) -> int:
        return len(self.rec.moves_uci) if self.rec else 0

    def goto(self, ply: int, animate: bool = True) -> None:
        if self.game is None:
            return
        ply = max(0, min(self.total, ply))
        cur = self.ply
        if ply == cur:
            return
        if ply > cur:
            recs = self.game.redo(ply - cur)
        else:
            recs = self.game.undo(cur - ply)
        self.board.cancel_all()
        if animate and abs(ply - cur) == 1 and self.board.animator.enabled:
            check_sq = None
            if ply > cur and self.game.status.in_check:
                check_sq = self.game.board.king(self.game.turn)
            self.board.play(build_move_animations(recs[0], reverse=ply < cur, check_sq=check_sq,
                                                  mate=self.game.status.reason == "checkmate"))
            sfx.play("move")
        else:
            self.board.animator.clear()
            self.board.hidden_squares = set()
        self._scroll_to_ply()

    def step(self, delta: int) -> None:
        self.playing = False if delta < 0 else self.playing
        self.goto(self.ply + delta)

    def toggle_play(self) -> None:
        if self.ply >= self.total:
            self.goto(0, animate=False)
        self.playing = not self.playing
        self._play_t = 0.0

    def _back(self) -> None:
        self.app.go_to(self.return_to)

    def export(self) -> None:
        try:
            path = export_pgn(self.rec)
            self.message = f"PGN disimpan: {path.parent.name}/{path.name}"
        except OSError as exc:
            self.message = f"Gagal menyimpan PGN: {exc}"
        self.message_t = 6.0

    def continue_game(self) -> None:
        if self.rec is None or self.rec.finished:
            return
        rec = self.rec
        try:
            GameRepository.to_game(rec)
        except ValueError as exc:
            self.message, self.message_t = str(exc), 6.0
            return
        self.app.go_to("game", setup=lambda: self.app.screens.screens["game"].load_record(rec))

    # ----------------------------------------------------------------- input
    def on_enter(self):
        self.enter_t = 0.0
        for b in self.btns.values():
            b.reset()

    def on_resize(self, size):
        self._layout_size = None

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            k = event.key
            if k == pygame.K_ESCAPE:
                self._back()
            elif k == pygame.K_LEFT:
                self.step(-1)
            elif k == pygame.K_RIGHT:
                self.step(1)
            elif k == pygame.K_HOME:
                self.goto(0)
            elif k == pygame.K_END:
                self.goto(self.total)
            elif k == pygame.K_SPACE:
                self.toggle_play()
            elif k == pygame.K_f:
                self.board.flip()
            return
        if event.type == pygame.MOUSEWHEEL and self.list_rect.collidepoint(pygame.mouse.get_pos()):
            self.scroll_target = clamp(self.scroll_target - event.y * 44, 0, self._max_scroll())
            return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for rect, ply in self.cell_rects:
                if rect.collidepoint(event.pos) and self.list_rect.collidepoint(event.pos):
                    self.playing = False
                    sfx.play("click")
                    self.goto(ply)
                    return
        for name, b in self.btns.items():
            if name == "continue" and not self._can_continue():
                continue
            b.handle_event(event)

    def _can_continue(self) -> bool:
        return self.rec is not None and not self.rec.finished

    # ---------------------------------------------------------------- update
    def _rows(self):
        return rows_from_sans(self.rec.start_fen, self.rec.moves_san) if self.rec else []

    def _max_scroll(self) -> float:
        return max(0.0, len(self._rows()) * ROW_H + 8 - (self.list_rect.h - 8))

    def _scroll_to_ply(self):
        if not self.rec or not hasattr(self, "list_rect"):
            return
        row, _ = ply_cell(self.rec.start_fen, max(0, self.ply - 1))
        view = self.list_rect.h - 8
        top, bottom = row * ROW_H, row * ROW_H + ROW_H
        if top < self.scroll_target:
            self.scroll_target = top
        elif bottom > self.scroll_target + view:
            self.scroll_target = bottom - view
        self.scroll_target = clamp(self.scroll_target, 0, self._max_scroll())

    def update(self, dt):
        self._layout(self.app.screen.get_size())
        self.enter_t += dt
        self.board.animator.enabled = bool(self.app.settings.get("animation"))
        self.board.update(dt, pygame.mouse.get_pos())
        if self.playing:
            if self.ply >= self.total:
                self.playing = False
            else:
                self._play_t += dt
                if self._play_t >= AUTOPLAY_STEP:
                    self._play_t = 0.0
                    self.goto(self.ply + 1)
        self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 12)
        self.message_t = max(0.0, self.message_t - dt)
        mp = pygame.mouse.get_pos()
        self.btns["play"].text = "Pause" if self.playing else "Play"
        for n in ("first", "prev"):
            self.btns[n].enabled = self.ply > 0
        for n in ("next", "last"):
            self.btns[n].enabled = self.ply < self.total
        for b in self.btns.values():
            b.update(dt, mp)

    # ---------------------------------------------------------------- layout
    def _layout(self, size):
        if size == self._layout_size:
            return
        self._layout_size = size
        w, h = size
        panel_w = 340 if w >= 1180 else 300
        frame, side_gap = 10, 24
        grid = min(h - 2 * PAD - 2 * frame, w - (2 * PAD + side_gap + panel_w + 2 * frame))
        grid = max(320, grid // 8 * 8)
        left_free = w - panel_w - 2 * PAD - side_gap
        gx = PAD + max(0, (left_free - (grid + 2 * frame)) // 2)
        gy = (h - grid) // 2
        self.board.set_rect(pygame.Rect(gx + frame, gy, grid, grid))
        self.frame_rect = self.board.rect.inflate(2 * frame, 2 * frame)
        self.panel = pygame.Rect(w - PAD - panel_w, PAD, panel_w, h - 2 * PAD)
        inner = self.panel.inflate(-24, -24)
        gap = 10
        y = inner.y
        self.header_rect = pygame.Rect(inner.x, y, inner.w, 34)
        y += 34 + gap
        self.info_rect = pygame.Rect(inner.x, y, inner.w, 104)
        y += 104 + gap
        bottom = inner.bottom
        self.cont_rect = pygame.Rect(inner.x, bottom - 46, inner.w, 46)
        bottom -= 46 + gap
        self.act_y = bottom - 40
        bottom -= 40 + gap
        self.nav_y = bottom - 40
        bottom -= 40 + gap
        self.list_rect = pygame.Rect(inner.x, y, inner.w, max(80, bottom - y))
        self.btns["back"].set_rect(pygame.Rect(inner.x, self.header_rect.y, 84, 34))
        bw = (inner.w - 4 * 8) // 5
        for i, n in enumerate(("first", "prev", "play", "next", "last")):
            self.btns[n].set_rect(pygame.Rect(inner.x + i * (bw + 8), self.nav_y, bw, 40))
        half = (inner.w - 8) // 2
        self.btns["flip"].set_rect(pygame.Rect(inner.x, self.act_y, half, 40))
        self.btns["export"].set_rect(pygame.Rect(inner.x + half + 8, self.act_y, half, 40))
        self.btns["continue"].set_rect(self.cont_rect)

    # ------------------------------------------------------------------ draw
    def draw(self, surface):
        self._layout(surface.get_size())
        if self.rec is None:
            return
        p = ease_out_cubic(clamp(self.enter_t / 0.45))
        draw_soft_shadow(surface, self.frame_rect, radius=22, spread=22, alpha=int(110 * p), hollow=True)
        draw_glass_panel(surface, self.frame_rect, radius=20, fill=Colors.SECONDARY_BG, fill_alpha=int(235 * p),
                         border_alpha=int(36 * p), ring=34)
        self.board.draw(surface)
        draw_glass_panel(surface, self.panel, radius=22, fill=Colors.SECONDARY_BG, fill_alpha=int(165 * p), border_alpha=int(30 * p))
        self.btns["back"].draw(surface, alpha=p)
        draw_text(surface, "Game Review", get_font(15, True), Colors.ACCENT, (self.header_rect.right, self.header_rect.centery),
                  anchor="midright")
        self._draw_info(surface)
        self._draw_moves(surface)
        for n in ("first", "prev", "play", "next", "last", "flip", "export"):
            self.btns[n].draw(surface, alpha=p)
        if self._can_continue():
            self.btns["continue"].draw(surface, alpha=p)
        elif self.message and self.message_t > 0:
            for i, line in enumerate(wrap_text(self.message, get_font(13), self.cont_rect.w)[:2]):
                draw_text(surface, line, get_font(13), Colors.SUCCESS if "disimpan" in self.message else Colors.DANGER,
                          (self.cont_rect.x, self.cont_rect.y + 4 + i * 18))
        if self._can_continue() and self.message and self.message_t > 0:
            draw_text(surface, self.message, get_font(13), Colors.DANGER, (self.cont_rect.x, self.cont_rect.y - 20))

    def _draw_info(self, surface):
        r, rec = self.info_rect, self.rec
        draw_glass_panel(surface, r, radius=14, fill=(30, 37, 54), fill_alpha=220, border_alpha=24)
        draw_text(surface, f"{rec.white_name}", get_font(16, True), Colors.TEXT_PRIMARY, (r.x + 14, r.y + 10))
        draw_text(surface, "White", get_font(12), Colors.TEXT_SECONDARY, (r.right - 14, r.y + 12), anchor="topright")
        draw_text(surface, f"{rec.black_name}", get_font(16, True), Colors.TEXT_PRIMARY, (r.x + 14, r.y + 32))
        draw_text(surface, "Black", get_font(12), Colors.TEXT_SECONDARY, (r.right - 14, r.y + 34), anchor="topright")
        if rec.finished:
            text = {"1-0": "1-0  White wins", "0-1": "0-1  Black wins"}.get(rec.result, "1/2-1/2  Draw")
            color = Colors.ACCENT
        else:
            text, color = "In progress (unfinished)", Colors.ORANGE
        draw_text(surface, text, get_font(14, True), color, (r.x + 14, r.y + 58))
        extra = f"{rec.mode_label}"
        if rec.mode == GameMode.AI and rec.ai_difficulty:
            from core.difficulty import get_level
            extra += f" \u00b7 {get_level(rec.ai_difficulty)['label']}"
        extra += f" \u00b7 {local_dt(rec.start_time).strftime('%d %b %Y %H:%M')}"
        draw_text(surface, extra, get_font(12), Colors.TEXT_SECONDARY, (r.x + 14, r.y + 80))

    def _draw_moves(self, surface):
        rect = self.list_rect
        draw_glass_panel(surface, rect, radius=14, fill=(20, 25, 38), fill_alpha=200, border_alpha=20)
        rows = self._rows()
        cur = self.ply - 1
        cur_cell = ply_cell(self.rec.start_fen, cur) if cur >= 0 else None
        view = rect.inflate(-8, -8)
        old = surface.get_clip()
        surface.set_clip(view)
        self.cell_rects = []
        num_w = 38
        col_w = (view.w - num_w - 14) // 2
        font, bold = get_font(15), get_font(15, True)
        offset = 1 if self.rec.start_fen.split()[1] == "b" else 0
        for i, (num, w_san, b_san) in enumerate(rows):
            y = view.y + 4 + i * ROW_H - int(self.scroll)
            if y + ROW_H < view.y or y > view.bottom:
                continue
            if i % 2 == 0:
                s = pygame.Surface((view.w, ROW_H), pygame.SRCALPHA)
                s.fill((255, 255, 255, 8))
                surface.blit(s, (view.x, y))
            draw_text(surface, f"{num}.", font, Colors.TEXT_SECONDARY, (view.x + 8, y + 4))
            for col, san in enumerate((w_san, b_san)):
                if not san:
                    continue
                cx = view.x + num_w + col * col_w
                cell = pygame.Rect(cx - 4, y + 2, col_w - 6, ROW_H - 4)
                self.cell_rects.append((cell, 2 * i + col - offset + 1))
                is_cur = cur_cell == (i, col)
                if is_cur:
                    pygame.draw.rect(surface, Colors.ACCENT, cell, border_radius=6)
                elif cell.collidepoint(pygame.mouse.get_pos()):
                    pygame.draw.rect(surface, (255, 255, 255, 30), cell, border_radius=6)
                draw_text(surface, san, bold if is_cur else font, Colors.BACKGROUND if is_cur else Colors.TEXT_PRIMARY,
                          (cx + 2, y + 4))
        surface.set_clip(old)
        draw_text(surface, f"Move {self.ply} / {self.total}", get_font(12, True), Colors.TEXT_SECONDARY,
                  (rect.right - 10, rect.y + 8), anchor="topright")
