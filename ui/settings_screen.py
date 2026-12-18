"""Layar Settings (3 tab). Setiap perubahan langsung diterapkan dan disimpan permanen ke config/settings.json."""
from __future__ import annotations

import chess
import pygame

from audio.sound_manager import sfx
from core.constants import APP_STAGE, APP_VERSION, BOARD_THEMES, Colors, PIECE_THEMES
from core.difficulty import DIFFICULTY_LEVELS, DIFFICULTY_ORDER, elo_text
from core.settings_manager import DEFAULTS
from ui.chess_board import PieceSet
from ui.components import (Button, TextInput, Toggle, clamp, draw_glass_panel, draw_soft_shadow, draw_text,
                           ease_in_out, ease_out_cubic, get_font, lerp_color, wrap_text)
from ui.difficulty_screen import LEVEL_COLORS
from ui.screen_manager import Screen

TABS = ["Gameplay", "Appearance", "Audio & Data"]
ROW = 64
PIECE_LABELS = {"cburnett": "Classic", "chessnut": "Modern"}
THEME_LABELS = {"classic": "Classic", "midnight": "Midnight", "walnut": "Walnut"}


class SettingsScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.origin = "main_menu"
        self.enter_t = 0.0
        self.tab = 0
        self.hit: dict[str, list[tuple[pygame.Rect, object]]] = {}
        self.tab_rects: list[pygame.Rect] = []
        self.hover: dict = {}
        self.pieces = PieceSet(app.settings.get("piece_theme"))
        self.confirm = ""
        self.confirm_t = 0.0
        self.note, self.note_t = "", 0.0
        s = app.settings
        self.name = TextInput(s.get("player_name"), placeholder="Player", font_size=17, max_len=16, on_submit=self._commit_name)
        self.tg_anim = Toggle("Animations", bool(s.get("animation")), "Gerakan bidak, efek capture, dan transisi.",
                              lambda v: self._set("animation", v))
        self.tg_flip = Toggle("Auto-flip board (Local)", bool(s.get("auto_flip")), "Papan berputar tiap giliran di Two Players.",
                              lambda v: self._set("auto_flip", v))
        self.tg_full = Toggle("Fullscreen", bool(s.get("fullscreen")), "Juga bisa diubah dengan tombol F11.",
                              lambda v: self.app.set_fullscreen(v))
        self.tg_sound = Toggle("Sound effects", bool(s.get("sound")), "Suara langkah, capture, check, dan hasil.",
                               lambda v: self._set("sound", v))
        self.btn_back = Button("Back", self._back, primary=True, font_size=19)
        self.btn_reset = Button("Reset to defaults", self._reset, font_size=16)
        self.btn_res_prev = Button("<", lambda: self._step_resolution(-1), font_size=18)
        self.btn_res_next = Button(">", lambda: self._step_resolution(1), font_size=18)
        self.btn_test = Button("Test sound", lambda: sfx.play("capture"), font_size=16)
        self.btn_engine = Button("Engine Settings", self._open_engine, font_size=16)
        self.btn_clear = Button("Clear history", self._clear_history, font_size=16)
        self._buttons = [self.btn_back, self.btn_reset, self.btn_res_prev, self.btn_res_next, self.btn_test,
                         self.btn_engine, self.btn_clear]

    # ---------------------------------------------------------------- state
    def set_origin(self, origin: str) -> None:
        self.origin = origin

    def on_enter(self):
        self.enter_t = 0.0
        self.confirm = ""
        self._refresh_from_settings()
        for b in self._buttons:
            b.reset()

    def _refresh_from_settings(self):
        s = self.app.settings
        if not self.name.focused:
            self.name.set_text(s.get("player_name") or "")
        self.tg_anim.value = bool(s.get("animation"))
        self.tg_flip.value = bool(s.get("auto_flip"))
        self.tg_full.value = bool(s.get("fullscreen"))
        self.tg_sound.value = bool(s.get("sound"))
        self.pieces = PieceSet(s.get("piece_theme"))

    def _set(self, key, value):
        self.app.settings.set(key, value)
        self.app.apply_settings()

    def _commit_name(self):
        text = self.name.text.strip() or "Player"
        if text != self.app.settings.get("player_name"):
            self._set("player_name", text)
        self.name.set_text(self.app.settings.get("player_name"))
        self.name.focus(False)

    def _back(self):
        self._commit_name()
        self.app.go_to(self.origin)

    def _open_engine(self):
        def setup():
            self.app.screens.screens["engine_setup"].return_to = "settings"
        self.app.go_to("engine_setup", setup=setup)

    def _step_resolution(self, delta: int):
        sizes = self.app.available_resolutions()
        cur = tuple(self.app.settings.get("resolution"))
        idx = min(range(len(sizes)), key=lambda i: abs(sizes[i][0] - cur[0]) + abs(sizes[i][1] - cur[1]))
        idx = max(0, min(len(sizes) - 1, idx + delta))
        self.app.set_resolution(*sizes[idx])

    def _clear_history(self):
        repo = getattr(self.app, "repo", None)
        if repo is None:
            return
        if self.confirm == "clear" and self.confirm_t > 0:
            self.confirm = ""
            repo.delete_all()
            self.note, self.note_t = "Seluruh riwayat permainan dihapus.", 4.0
        else:
            self.confirm, self.confirm_t = "clear", 3.0

    def _reset(self):
        if self.confirm == "reset" and self.confirm_t > 0:
            self.confirm = ""
            keep = {"stockfish_path"}
            for k, v in DEFAULTS.items():
                if k not in keep:
                    self.app.settings.set(k, list(v) if isinstance(v, list) else v, autosave=False)
            self.app.settings.save()
            self.app.set_fullscreen(bool(DEFAULTS["fullscreen"]))
            self.app.set_resolution(*DEFAULTS["resolution"])
            self.name.focus(False)
            self.app.apply_settings()
            self._refresh_from_settings()
            self.note, self.note_t = "Pengaturan dikembalikan ke default.", 4.0
        else:
            self.confirm, self.confirm_t = "reset", 3.0

    def _activate(self, key: str, value) -> None:
        sfx.play("click")
        if key == "difficulty":
            self._set("ai_difficulty", value)
        elif key == "orientation":
            self._set("board_orientation", value)
        elif key == "board_theme":
            self._set("board_theme", value)
        elif key == "piece_theme":
            self._set("piece_theme", value)
            self.pieces = PieceSet(value)

    # --------------------------------------------------------------- events
    def handle_event(self, event):
        if self.tab == 0:
            was_focused = self.name.focused
            consumed = self.name.handle_event(event)
            if was_focused and not self.name.focused:       # klik di luar kolom = simpan nama
                self._commit_name()
            if consumed:
                return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.name.focused:
                self._commit_name()
            else:
                self._back()
            return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.name.focused is False and self.tab == 0:
                pass
            for i, r in enumerate(self.tab_rects):
                if r.collidepoint(event.pos) and i != self.tab:
                    sfx.play("click")
                    self._commit_name()
                    self.tab = i
                    self.confirm = ""
                    return
            for key, lst in self.hit.items():
                for r, value in lst:
                    if r.collidepoint(event.pos):
                        self._activate(key, value)
                        return
        if event.type == pygame.MOUSEBUTTONDOWN and self.name.focused and not self.name.rect.collidepoint(event.pos):
            self._commit_name()
        for tg in self._active_toggles():
            if tg.handle_event(event):
                return
        for b in self._active_buttons():
            b.handle_event(event)

    def _active_toggles(self):
        return {0: [self.tg_anim, self.tg_flip], 1: [self.tg_full], 2: [self.tg_sound]}[self.tab]

    def _active_buttons(self):
        extra = {0: [], 1: [self.btn_res_prev, self.btn_res_next], 2: [self.btn_test, self.btn_engine, self.btn_clear]}[self.tab]
        return [self.btn_back, self.btn_reset] + extra

    # --------------------------------------------------------------- update
    def update(self, dt):
        self.enter_t += dt
        self.name.update(dt)
        self.confirm_t = max(0.0, self.confirm_t - dt)
        if self.confirm_t <= 0:
            self.confirm = ""
        self.note_t = max(0.0, self.note_t - dt)
        self._refresh_from_settings()
        mp = pygame.mouse.get_pos()
        for tg in (self.tg_anim, self.tg_flip, self.tg_full, self.tg_sound):
            tg.update(dt, mp)
        self.btn_reset.text = "Sure?" if self.confirm == "reset" else "Reset to defaults"
        self.btn_clear.text = "Sure?" if self.confirm == "clear" else "Clear history"
        full = bool(self.app.settings.get("fullscreen"))
        self.btn_res_prev.enabled = self.btn_res_next.enabled = not full
        for b in self._buttons:
            b.update(dt, mp)
        for key in list(self.hit):
            for r, value in self.hit[key]:
                k = (key, value)
                t = 1.0 if r.collidepoint(mp) else 0.0
                self.hover[k] = self.hover.get(k, 0.0) + (t - self.hover.get(k, 0.0)) * min(1.0, dt * 14)

    # ----------------------------------------------------------------- draw
    def draw(self, surface):
        w, h = surface.get_size()
        p = ease_out_cubic(clamp(self.enter_t / 0.4))
        panel = pygame.Rect(0, 0, min(900, w - 50), min(600, h - 30))
        panel.center = (w // 2, h // 2 + int((1 - p) * 20))
        draw_soft_shadow(surface, panel, radius=26, spread=24, alpha=int(110 * p), hollow=True)
        draw_glass_panel(surface, panel, radius=26, fill=Colors.SECONDARY_BG, fill_alpha=int(238 * p), border_alpha=int(40 * p))
        x, iw = panel.x + 36, panel.w - 72
        draw_text(surface, "Settings", get_font(34, True), Colors.TEXT_PRIMARY, (x, panel.y + 26), alpha=255 * p)
        draw_text(surface, "Perubahan langsung diterapkan dan tersimpan.", get_font(14), Colors.TEXT_SECONDARY,
                  (panel.right - 36, panel.y + 40), anchor="topright", alpha=255 * p)
        # tab
        self.tab_rects = []
        tx = x
        for i, label in enumerate(TABS):
            f = get_font(16, True)
            r = pygame.Rect(tx, panel.y + 80, f.size(label)[0] + 36, 38)
            self.tab_rects.append(r)
            sel = i == self.tab
            pygame.draw.rect(surface, Colors.ACCENT if sel else (34, 41, 60), r, border_radius=19)
            if not sel and r.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(surface, Colors.ACCENT, r, width=1, border_radius=19)
            draw_text(surface, label, f, Colors.BACKGROUND if sel else Colors.TEXT_PRIMARY, r.center, anchor="center")
            tx += r.w + 10
        content = pygame.Rect(x, panel.y + 140, iw, panel.h - 140 - 92)
        self.hit = {}
        [self._tab_gameplay, self._tab_appearance, self._tab_audio][self.tab](surface, content, p)
        by = panel.bottom - 30 - 48
        self.btn_back.set_rect(pygame.Rect(x, by, 160, 48))
        self.btn_reset.set_rect(pygame.Rect(panel.right - 36 - 190, by, 190, 48))
        self.btn_back.draw(surface, alpha=p)
        self.btn_reset.draw(surface, alpha=p)
        if self.note and self.note_t > 0:
            draw_text(surface, self.note, get_font(14, True), Colors.SUCCESS, (panel.centerx, by + 24), anchor="center")

    # ---- helper baris
    def _label(self, surface, rect, text, sub=""):
        draw_text(surface, text, get_font(17, True), Colors.TEXT_PRIMARY, (rect.x, rect.y + 6))
        if sub:
            draw_text(surface, sub, get_font(13), Colors.TEXT_SECONDARY, (rect.x, rect.y + 30))

    def _pills(self, surface, key, rect, options, selected, colors=None):
        n, gap = len(options), 8
        pw = (rect.w - gap * (n - 1)) // n
        out = []
        for i, (value, label) in enumerate(options):
            r = pygame.Rect(rect.x + i * (pw + gap), rect.y, pw, rect.h)
            sel = value == selected
            hov = ease_in_out(self.hover.get((key, value), 0.0))
            color = (colors or {}).get(value, Colors.ACCENT)
            pygame.draw.rect(surface, color if sel else lerp_color((30, 37, 54), Colors.PANEL_HOVER, hov), r, border_radius=r.h // 2)
            pygame.draw.rect(surface, color if sel else lerp_color((70, 80, 104), color, hov), r, width=2, border_radius=r.h // 2)
            draw_text(surface, label, get_font(15, True), Colors.BACKGROUND if sel else Colors.TEXT_PRIMARY, r.center, anchor="center")
            out.append((r, value))
        self.hit[key] = out

    # ---- tab Gameplay
    def _tab_gameplay(self, surface, c, p):
        s = self.app.settings
        ctrl_x, ctrl_w = c.x + 280, c.w - 280
        r = pygame.Rect(c.x, c.y, c.w, ROW)
        self._label(surface, r, "Player name", "Dipakai di permainan baru.")
        self.name.rect = pygame.Rect(ctrl_x, r.y + 4, min(ctrl_w, 320), 42)
        self.name.draw(surface)
        r = r.move(0, ROW)
        self._label(surface, r, "AI difficulty", "Perkiraan: " + elo_text(DIFFICULTY_LEVELS.get(s.get("ai_difficulty"), DIFFICULTY_LEVELS["intermediate"])))
        self._pills(surface, "difficulty", pygame.Rect(ctrl_x, r.y + 4, ctrl_w, 40),
                    [(k, DIFFICULTY_LEVELS[k]["label"]) for k in DIFFICULTY_ORDER], s.get("ai_difficulty"), LEVEL_COLORS)
        r = r.move(0, ROW)
        self._label(surface, r, "Board orientation", "Sisi bawah papan pada permainan baru.")
        self._pills(surface, "orientation", pygame.Rect(ctrl_x, r.y + 4, min(ctrl_w, 360), 40),
                    [("white", "White at bottom"), ("black", "Black at bottom")], s.get("board_orientation"))
        self.tg_anim.rect = pygame.Rect(c.x, c.y + 3 * ROW + 4, (c.w - 12) // 2, 56)
        self.tg_flip.rect = pygame.Rect(c.x + self.tg_anim.rect.w + 12, c.y + 3 * ROW + 4, (c.w - 12) // 2, 56)
        self.tg_anim.draw(surface)
        self.tg_flip.draw(surface)

    # ---- tab Appearance
    def _tab_appearance(self, surface, c, p):
        s = self.app.settings
        ctrl_x, ctrl_w = c.x + 200, c.w - 200
        r = pygame.Rect(c.x, c.y, c.w, 96)
        self._label(surface, r, "Board theme")
        names = list(BOARD_THEMES)
        cw = (min(ctrl_w, 620) - 2 * 12) // 3
        rects = []
        for i, name in enumerate(names):
            cr = pygame.Rect(ctrl_x + i * (cw + 12), r.y, cw, 88)
            rects.append((cr, name))
            self._theme_card(surface, cr, name)
        self.hit["board_theme"] = rects
        r = pygame.Rect(c.x, c.y + 104, c.w, 96)
        self._label(surface, r, "Piece theme")
        rects = []
        current = {"default": "cburnett"}.get(s.get("piece_theme"), s.get("piece_theme"))
        for i, name in enumerate(PIECE_THEMES):
            cr = pygame.Rect(ctrl_x + i * (cw + 12), r.y, cw, 88)
            rects.append((cr, name))
            self._piece_card(surface, cr, name, name == current)
        self.hit["piece_theme"] = rects
        y = c.y + 210
        self.tg_full.rect = pygame.Rect(c.x, y, (c.w - 12) // 2, 56)
        self.tg_full.draw(surface)
        res_r = pygame.Rect(c.x + self.tg_full.rect.w + 12, y, self.tg_full.rect.w, 56)
        draw_glass_panel(surface, res_r, radius=14, fill=(26, 32, 48), fill_alpha=230, border_alpha=26)
        full = bool(s.get("fullscreen"))
        draw_text(surface, "Resolution", get_font(17, True), Colors.TEXT_PRIMARY, (res_r.x + 16, res_r.y + 9))
        draw_text(surface, "Tidak berlaku saat fullscreen." if full else "Ukuran jendela.", get_font(13), Colors.TEXT_SECONDARY,
                  (res_r.x + 16, res_r.y + 32))
        w_, h_ = s.get("resolution")
        self.btn_res_next.set_rect(pygame.Rect(res_r.right - 52, res_r.y + 10, 36, 36))
        self.btn_res_prev.set_rect(pygame.Rect(res_r.right - 52 - 136 - 36, res_r.y + 10, 36, 36))
        draw_text(surface, f"{w_} x {h_}", get_font(16, True), Colors.TEXT_SECONDARY if full else Colors.ACCENT,
                  (res_r.right - 52 - 68 - 4, res_r.centery), anchor="center")
        self.btn_res_prev.draw(surface)
        self.btn_res_next.draw(surface)

    def _card_base(self, surface, r, selected, key):
        hov = ease_in_out(self.hover.get(key, 0.0))
        draw_glass_panel(surface, r.move(0, int(-2 * hov)), radius=16, fill=lerp_color((30, 37, 54), Colors.PANEL_HOVER, hov),
                         fill_alpha=240, border=Colors.ACCENT if selected else (255, 255, 255),
                         border_alpha=255 if selected else int(30 + 80 * hov), border_width=2 if selected else 1)

    def _theme_card(self, surface, r, name):
        sel = self.app.settings.get("board_theme") == name
        self._card_base(surface, r, sel, ("board_theme", name))
        th = BOARD_THEMES[name]
        sq = 20
        for row in range(2):
            for col in range(6):
                color = th["light"] if (row + col) % 2 == 0 else th["dark"]
                pygame.draw.rect(surface, color, (r.x + 16 + col * sq, r.y + 14 + row * sq, sq, sq))
        draw_text(surface, THEME_LABELS.get(name, name), get_font(15, True), Colors.ACCENT if sel else Colors.TEXT_PRIMARY,
                  (r.x + 16, r.bottom - 30))

    def _piece_card(self, surface, r, name, sel):
        self._card_base(surface, r, sel, ("piece_theme", name))
        ps = PieceSet(name)
        for i, pt in enumerate((chess.KING, chess.KNIGHT)):
            spr = ps.get(chess.Piece(pt, chess.WHITE if i == 0 else chess.BLACK), 40)
            surface.blit(spr, (r.x + 14 + i * 40, r.y + 10))
        draw_text(surface, PIECE_LABELS.get(name, name), get_font(15, True), Colors.ACCENT if sel else Colors.TEXT_PRIMARY,
                  (r.x + 16, r.bottom - 30))

    # ---- tab Audio & Data
    def _tab_audio(self, surface, c, p):
        self.tg_sound.rect = pygame.Rect(c.x, c.y, c.w - 150, 56)
        self.tg_sound.draw(surface)
        self.btn_test.set_rect(pygame.Rect(c.right - 138, c.y + 8, 138, 40))
        self.btn_test.draw(surface)
        y = c.y + 76
        path = self.app.engines.locate()
        r = pygame.Rect(c.x, y, c.w - 190, 56)
        draw_glass_panel(surface, r, radius=14, fill=(26, 32, 48), fill_alpha=230, border_alpha=26)
        draw_text(surface, "Stockfish engine", get_font(17, True), Colors.TEXT_PRIMARY, (r.x + 16, r.y + 9))
        name = path.replace("\\", "/").split("/")[-1] if path else "Belum ditemukan"
        draw_text(surface, name[:60], get_font(13), Colors.SUCCESS if path else Colors.DANGER, (r.x + 16, r.y + 32))
        self.btn_engine.set_rect(pygame.Rect(c.right - 178, y + 8, 178, 40))
        self.btn_engine.draw(surface)
        y += 76
        repo = getattr(self.app, "repo", None)
        count = repo.count() if repo else 0
        r = pygame.Rect(c.x, y, c.w - 190, 56)
        draw_glass_panel(surface, r, radius=14, fill=(26, 32, 48), fill_alpha=230, border_alpha=26)
        draw_text(surface, "Game history", get_font(17, True), Colors.TEXT_PRIMARY, (r.x + 16, r.y + 9))
        draw_text(surface, f"{count} permainan tersimpan di data/chessmaster.db", get_font(13), Colors.TEXT_SECONDARY, (r.x + 16, r.y + 32))
        self.btn_clear.set_rect(pygame.Rect(c.right - 178, y + 8, 178, 40))
        self.btn_clear.draw(surface)
        draw_text(surface, f"ChessMaster AI v{APP_VERSION} \u00b7 {APP_STAGE}", get_font(13), Colors.TEXT_SECONDARY,
                  (c.x + 4, c.bottom - 18))
