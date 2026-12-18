"""Game History: daftar permainan tersimpan + pratinjau + Review / Continue / Export PGN / Delete."""
from __future__ import annotations

import logging
import sqlite3
import time

import pygame

from audio.sound_manager import sfx
from core.constants import Colors
from core.difficulty import get_level
from core.export import export_pgn
from core.game_state import GameMode
from database.game_repository import GameRecord, GameRepository, local_dt
from ui.chess_board import PieceSet
from ui.components import (Button, TextInput, clamp, draw_glass_panel, draw_soft_shadow, draw_text, ease_in_out,
                           ease_out_cubic, get_font, lerp_color, wrap_text)
from ui.mini_board import render_position
from ui.screen_manager import Screen

log = logging.getLogger(__name__)
ROW_H = 68
TABS = [(None, "All"), (GameMode.AI, "vs AI"), (GameMode.LOCAL, "Local"), (GameMode.PRACTICE, "Practice")]
TERMINATIONS = {"checkmate": "Checkmate", "resignation": "Resigned", "stalemate": "Stalemate",
                "insufficient_material": "Draw", "threefold_repetition": "Draw", "fifty_move_rule": "Draw",
                "in_progress": "Unfinished"}


def result_chip(rec: GameRecord) -> tuple[str, tuple]:
    if not rec.finished:
        return "OPEN", Colors.ORANGE
    outcome = rec.outcome_for_human()
    if outcome:
        return outcome.upper(), {"win": Colors.SUCCESS, "loss": Colors.DANGER, "draw": Colors.ACCENT}[outcome]
    if rec.result == "1/2-1/2":
        return "DRAW", Colors.ACCENT
    return rec.result, Colors.TEXT_PRIMARY


class HistoryScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.enter_t = 0.0
        self.mode_filter: str | None = None
        self.records: list[GameRecord] = []
        self.selected_id: int | None = None
        self.scroll = self.scroll_target = 0.0
        self.pieces = PieceSet(app.settings.get("piece_theme"))
        self._preview_cache: dict = {}
        self.confirm_delete = 0.0
        self.toast, self.toast_t, self.toast_color = "", 0.0, Colors.SUCCESS
        self._last_click = (None, 0.0)
        self.row_rects: list[tuple[pygame.Rect, GameRecord]] = []
        self.tab_rects: dict = {}
        self.search = TextInput(placeholder="Cari nama pemain...", font_size=15, max_len=24)
        self._last_search = ""
        self.stats = {"win": 0, "loss": 0, "draw": 0}
        self._layout_size = None
        self.btn_back = Button("Back", lambda: self.app.go_to("main_menu"), font_size=16)
        self.btn_review = Button("Review", self.open_review, primary=True, font_size=18)
        self.btn_continue = Button("Continue Game", self.continue_game, font_size=16)
        self.btn_export = Button("Export PGN", self.export, font_size=16)
        self.btn_delete = Button("Delete", self.delete_selected, font_size=16)
        self.btn_clear = Button("Clear All", self.clear_all, font_size=14)
        self._buttons = [self.btn_back, self.btn_review, self.btn_continue, self.btn_export, self.btn_delete, self.btn_clear]
        self.confirm = ""                                              # "delete" | "clear"

    # --------------------------------------------------------------- data
    @property
    def repo(self):
        return getattr(self.app, "repo", None)

    def on_enter(self):
        self.enter_t = 0.0
        self.confirm = ""
        self.pieces = PieceSet(self.app.settings.get("piece_theme"))
        self._preview_cache.clear()
        self.reload()
        for b in self._buttons:
            b.reset()

    def on_settings_changed(self):
        self.pieces = PieceSet(self.app.settings.get("piece_theme"))
        self._preview_cache.clear()

    def reload(self, keep_selection: bool = True) -> None:
        if self.repo is None:
            self.records, self.selected_id = [], None
            return
        try:
            self.records = self.repo.list(mode=self.mode_filter, search=self.search.text.strip() or None, limit=300)
            self.stats = self.repo.ai_stats()
        except sqlite3.Error as exc:
            log.error("Gagal membaca riwayat: %s", exc)
            self.records = []
        ids = [r.id for r in self.records]
        if not (keep_selection and self.selected_id in ids):
            self.selected_id = ids[0] if ids else None
        self.scroll_target = clamp(self.scroll_target, 0, self._max_scroll())

    @property
    def selected(self) -> GameRecord | None:
        return next((r for r in self.records if r.id == self.selected_id), None)

    def _say(self, text: str, ok: bool = True) -> None:
        self.toast, self.toast_t = text, 5.0
        self.toast_color = Colors.SUCCESS if ok else Colors.DANGER

    # ------------------------------------------------------------ actions
    def open_review(self) -> None:
        rec = self.selected
        if rec is None:
            return
        try:
            review = self.app.screens.screens["review"]
            GameRepository.to_game(rec)
        except ValueError as exc:
            self._say(str(exc), ok=False)
            return
        self.app.go_to("review", setup=lambda: review.load(rec, "history"))

    def continue_game(self) -> None:
        rec = self.selected
        if rec is None or rec.finished:
            return
        try:
            GameRepository.to_game(rec)
        except ValueError as exc:
            self._say(str(exc), ok=False)
            return
        self.app.go_to("game", setup=lambda: self.app.screens.screens["game"].load_record(rec))

    def export(self) -> None:
        rec = self.selected
        if rec is None:
            return
        try:
            path = export_pgn(rec)
            self._say(f"PGN disimpan: {path.parent.name}/{path.name}")
        except OSError as exc:
            self._say(f"Gagal menyimpan PGN: {exc}", ok=False)

    def delete_selected(self) -> None:
        if self.selected is None:
            return
        if self.confirm == "delete" and self.confirm_delete > 0:
            self.confirm = ""
            if self.repo:
                self.repo.delete(self.selected_id)
            self._preview_cache.pop(self.selected_id, None)
            self._say("Permainan dihapus.")
            self.reload(keep_selection=False)
        else:
            self.confirm, self.confirm_delete = "delete", 3.0

    def clear_all(self) -> None:
        if not self.records and self.repo and self.repo.count() == 0:
            return
        if self.confirm == "clear" and self.confirm_delete > 0:
            self.confirm = ""
            if self.repo:
                self.repo.delete_all()
            self._preview_cache.clear()
            self._say("Seluruh riwayat dihapus.")
            self.reload(keep_selection=False)
        else:
            self.confirm, self.confirm_delete = "clear", 3.0

    def _set_filter(self, mode) -> None:
        if mode != self.mode_filter:
            self.mode_filter = mode
            self.scroll = self.scroll_target = 0.0
            self.reload(keep_selection=False)

    def _move_selection(self, delta: int) -> None:
        ids = [r.id for r in self.records]
        if not ids:
            return
        i = ids.index(self.selected_id) if self.selected_id in ids else 0
        self.selected_id = ids[max(0, min(len(ids) - 1, i + delta))]
        self.confirm = ""
        view_top, view_bottom = self.scroll_target, self.scroll_target + self.list_rect.h - 8
        row_y = ids.index(self.selected_id) * ROW_H
        if row_y < view_top:
            self.scroll_target = row_y
        elif row_y + ROW_H > view_bottom:
            self.scroll_target = row_y + ROW_H - (self.list_rect.h - 8)
        self.scroll_target = clamp(self.scroll_target, 0, self._max_scroll())

    # -------------------------------------------------------------- events
    def handle_event(self, event):
        if self.search.handle_event(event):
            return
        if event.type == pygame.KEYDOWN:
            k = event.key
            if k == pygame.K_ESCAPE:
                if self.search.focused:
                    self.search.focus(False)
                else:
                    self.app.go_to("main_menu")
            elif k == pygame.K_DOWN:
                self._move_selection(1)
            elif k == pygame.K_UP:
                self._move_selection(-1)
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.open_review()
            elif k == pygame.K_DELETE:
                self.delete_selected()
            return
        if event.type == pygame.MOUSEWHEEL and self.list_rect.collidepoint(pygame.mouse.get_pos()):
            self.scroll_target = clamp(self.scroll_target - event.y * 50, 0, self._max_scroll())
            return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for mode, r in self.tab_rects.items():
                if r.collidepoint(event.pos):
                    sfx.play("click")
                    self._set_filter(mode)
                    return
            if self.list_rect.collidepoint(event.pos):
                for r, rec in self.row_rects:
                    if r.collidepoint(event.pos):
                        now = time.monotonic()
                        if self._last_click[0] == rec.id and now - self._last_click[1] < 0.45:
                            self.selected_id = rec.id
                            self.open_review()
                            return
                        self._last_click = (rec.id, now)
                        self.selected_id = rec.id
                        self.confirm = ""
                        sfx.play("click")
                        return
        for b in self._buttons:
            if b in (self.btn_review, self.btn_export, self.btn_delete) and self.selected is None:
                continue
            if b is self.btn_continue and (self.selected is None or self.selected.finished):
                continue
            b.handle_event(event)

    # -------------------------------------------------------------- update
    def _max_scroll(self) -> float:
        if not hasattr(self, "list_rect"):
            return 0.0
        return max(0.0, len(self.records) * ROW_H + 8 - (self.list_rect.h - 8))

    def update(self, dt):
        self._layout(self.app.screen.get_size())
        self.enter_t += dt
        self.search.update(dt)
        if self.search.text != self._last_search:
            self._last_search = self.search.text
            self.reload(keep_selection=True)
        self.scroll += (self.scroll_target - self.scroll) * min(1.0, dt * 12)
        self.confirm_delete = max(0.0, self.confirm_delete - dt)
        if self.confirm_delete <= 0:
            self.confirm = ""
        self.toast_t = max(0.0, self.toast_t - dt)
        sel = self.selected
        self.btn_review.enabled = sel is not None
        self.btn_export.enabled = sel is not None
        self.btn_delete.enabled = sel is not None
        self.btn_delete.text = "Sure?" if self.confirm == "delete" else "Delete"
        self.btn_clear.text = "Sure?" if self.confirm == "clear" else "Clear All"
        self.btn_clear.enabled = bool(self.records) or (self.repo is not None and self.repo.count() > 0)
        mp = pygame.mouse.get_pos()
        for b in self._buttons:
            b.update(dt, mp)

    # -------------------------------------------------------------- layout
    def on_resize(self, size):
        self._layout_size = None

    def _layout(self, size):
        if size == self._layout_size:
            return
        self._layout_size = size
        w, h = size
        self.panel = pygame.Rect(0, 0, min(1160, w - 50), min(680, h - 30))
        self.panel.center = (w // 2, h // 2)
        x, y, pw = self.panel.x + 28, self.panel.y + 24, self.panel.w - 56
        self.detail_w = 340
        self.left_w = pw - self.detail_w - 20
        self.btn_back.set_rect(pygame.Rect(x, y, 90, 36))
        self.search.rect = pygame.Rect(x + self.left_w - 230, y, 230, 36)
        self.tab_y = y + 50
        self.list_rect = pygame.Rect(x, self.tab_y + 44, self.left_w, self.panel.bottom - 28 - (self.tab_y + 44) - 40)
        self.footer_y = self.list_rect.bottom + 10
        self.detail_rect = pygame.Rect(x + self.left_w + 20, y, self.detail_w, self.panel.bottom - 28 - y)
        self.btn_clear.set_rect(pygame.Rect(x + self.left_w - 110, self.footer_y, 110, 32))

    # ---------------------------------------------------------------- draw
    def draw(self, surface):
        self._layout(surface.get_size())
        p = ease_out_cubic(clamp(self.enter_t / 0.4))
        draw_soft_shadow(surface, self.panel, radius=26, spread=24, alpha=int(110 * p), hollow=True)
        draw_glass_panel(surface, self.panel, radius=26, fill=Colors.SECONDARY_BG, fill_alpha=int(235 * p),
                         border_alpha=int(40 * p))
        x = self.panel.x + 28
        self.btn_back.draw(surface, alpha=p)
        draw_text(surface, "Game History", get_font(26, True), Colors.TEXT_PRIMARY, (x + 108, self.btn_back.rect.centery),
                  anchor="midleft", alpha=255 * p)
        self.search.draw(surface)
        self._draw_tabs(surface, x)
        self._draw_list(surface)
        wins = self.stats
        draw_text(surface, f"vs AI:  {wins['win']} menang  \u00b7  {wins['loss']} kalah  \u00b7  {wins['draw']} seri",
                  get_font(13), Colors.TEXT_SECONDARY, (x + 4, self.footer_y + 8))
        self.btn_clear.draw(surface, alpha=p)
        self._draw_detail(surface, p)
        if self.toast and self.toast_t > 0:
            t = get_font(14, True).render(self.toast, True, Colors.BACKGROUND)
            box = t.get_rect(center=(self.panel.centerx, self.panel.bottom - 20)).inflate(28, 14)
            pygame.draw.rect(surface, self.toast_color, box, border_radius=12)
            surface.blit(t, t.get_rect(center=box.center))

    def _draw_tabs(self, surface, x):
        self.tab_rects = {}
        tx = x
        for mode, label in TABS:
            font = get_font(15, True)
            w = font.size(label)[0] + 32
            r = pygame.Rect(tx, self.tab_y, w, 34)
            self.tab_rects[mode] = r
            sel = mode == self.mode_filter
            pygame.draw.rect(surface, Colors.ACCENT if sel else (34, 41, 60), r, border_radius=17)
            if not sel and r.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(surface, Colors.ACCENT, r, width=1, border_radius=17)
            draw_text(surface, label, font, Colors.BACKGROUND if sel else Colors.TEXT_PRIMARY, r.center, anchor="center")
            tx += w + 8

    def _draw_list(self, surface):
        rect = self.list_rect
        draw_glass_panel(surface, rect, radius=16, fill=(20, 25, 38), fill_alpha=210, border_alpha=20)
        self.row_rects = []
        if not self.records:
            msg = ("Belum ada permainan tersimpan." if not (self.search.text or self.mode_filter)
                   else "Tidak ada permainan yang cocok dengan filter.")
            draw_text(surface, msg, get_font(17, True), Colors.TEXT_PRIMARY, (rect.centerx, rect.centery - 12), anchor="center")
            if not (self.search.text or self.mode_filter):
                draw_text(surface, "Mainkan satu permainan; otomatis tersimpan dan muncul di sini.", get_font(14),
                          Colors.TEXT_SECONDARY, (rect.centerx, rect.centery + 16), anchor="center")
            return
        view = rect.inflate(-8, -8)
        old = surface.get_clip()
        surface.set_clip(view)
        mp = pygame.mouse.get_pos()
        for i, rec in enumerate(self.records):
            y = view.y + 4 + i * ROW_H - int(self.scroll)
            if y + ROW_H < view.y or y > view.bottom:
                continue
            r = pygame.Rect(view.x, y, view.w, ROW_H - 6)
            self.row_rects.append((r, rec))
            sel = rec.id == self.selected_id
            hov = r.collidepoint(mp) and view.collidepoint(mp)
            fill = (46, 56, 80) if sel else (34, 41, 60) if hov else (27, 33, 49)
            pygame.draw.rect(surface, fill, r, border_radius=14)
            if sel:
                pygame.draw.rect(surface, Colors.ACCENT, r, width=2, border_radius=14)
            chip, color = result_chip(rec)
            c = pygame.Rect(r.x + 12, r.centery - 13, 62, 26)
            pygame.draw.rect(surface, color, c, border_radius=13)
            draw_text(surface, chip, get_font(13, True), Colors.BACKGROUND, c.center, anchor="center")
            draw_text(surface, f"{rec.white_name}  vs  {rec.black_name}", get_font(17, True), Colors.TEXT_PRIMARY,
                      (r.x + 88, r.y + 10))
            sub = rec.mode_label
            if rec.mode == GameMode.AI and rec.ai_difficulty:
                sub += f" \u00b7 {get_level(rec.ai_difficulty)['label']}"
            sub += f" \u00b7 {rec.move_count} moves \u00b7 {local_dt(rec.start_time).strftime('%d %b %Y %H:%M')}"
            draw_text(surface, sub, get_font(13), Colors.TEXT_SECONDARY, (r.x + 88, r.y + 34))
            draw_text(surface, TERMINATIONS.get(rec.termination, rec.termination), get_font(13, True),
                      Colors.ORANGE if not rec.finished else Colors.TEXT_SECONDARY, (r.right - 14, r.centery), anchor="midright")
        surface.set_clip(old)
        mx = self._max_scroll()
        if mx > 0:
            track = pygame.Rect(rect.right - 7, rect.y + 8, 3, rect.h - 16)
            pygame.draw.rect(surface, (255, 255, 255, 25), track, border_radius=2)
            th = max(26, int(track.h * (rect.h - 8) / (rect.h - 8 + mx)))
            ty = track.y + int((track.h - th) * (self.scroll / mx))
            pygame.draw.rect(surface, Colors.ACCENT, pygame.Rect(track.x, ty, 3, th), border_radius=2)

    def _draw_detail(self, surface, p):
        r = self.detail_rect
        draw_glass_panel(surface, r, radius=18, fill=(30, 37, 54), fill_alpha=225, border_alpha=26)
        rec = self.selected
        if rec is None:
            draw_text(surface, "Pilih permainan untuk melihat detail", get_font(15), Colors.TEXT_SECONDARY, r.center, anchor="center")
            return
        size = r.w - 40
        key = (rec.id, rec.final_fen, size, self.app.settings.get("board_theme"), self.app.settings.get("piece_theme"))
        if key not in self._preview_cache:
            if len(self._preview_cache) > 12:
                self._preview_cache.clear()
            flipped = rec.human_color == "black"
            self._preview_cache[key] = render_position(rec.final_fen, size, self.pieces,
                                                       self.app.settings.get("board_theme"), flipped)
        prev = self._preview_cache[key]
        surface.blit(prev, prev.get_rect(midtop=(r.centerx, r.y + 20)))
        y = r.y + 20 + prev.get_height() + 14
        chip, color = result_chip(rec)
        c = pygame.Rect(r.x + 20, y, 62, 26)
        pygame.draw.rect(surface, color, c, border_radius=13)
        draw_text(surface, chip, get_font(13, True), Colors.BACKGROUND, c.center, anchor="center")
        draw_text(surface, TERMINATIONS.get(rec.termination, rec.termination), get_font(15, True), Colors.TEXT_PRIMARY,
                  (c.right + 10, c.centery), anchor="midleft")
        draw_text(surface, f"{rec.white_name} vs {rec.black_name}", get_font(14), Colors.TEXT_SECONDARY, (r.x + 20, y + 34))
        by = r.bottom - 20 - 44
        half = (r.w - 40 - 10) // 2
        row2 = by - 44
        if not rec.finished:
            self.btn_continue.set_rect(pygame.Rect(r.x + 20, row2, r.w - 40, 38))
            self.btn_continue.draw(surface, alpha=p)
        self.btn_export.set_rect(pygame.Rect(r.x + 20, by + 4, half, 40))
        self.btn_delete.set_rect(pygame.Rect(r.x + 30 + half, by + 4, half, 40))
        self.btn_review.set_rect(pygame.Rect(r.x + 20, (row2 - 54) if not rec.finished else (by - 50), r.w - 40, 44))
        self.btn_review.draw(surface, alpha=p)
        self.btn_export.draw(surface, alpha=p)
        self.btn_delete.draw(surface, alpha=p)
