"""Layar konfigurasi lokasi Stockfish: ketik/paste path, Browse, drag & drop, Auto-detect, Test."""
from __future__ import annotations

import pygame

from core.ai_engine import EngineProbe, find_stockfish, resolve_engine_path
from core.constants import Colors
from ui.components import (Button, TextInput, browse_for_file, clamp, draw_glass_panel, draw_soft_shadow,
                           draw_text, ease_out_cubic, get_font, lerp_color, wrap_text)
from ui.screen_manager import Screen

HELP = ("Belum punya Stockfish? Unduh versi Windows dari stockfishchess.org/download, ekstrak, lalu pilih file "
        ".exe-nya di sini. Anda juga bisa drag & drop file .exe ke jendela ini, atau menaruhnya di folder 'engine' "
        "di samping main.py agar ditemukan otomatis.")


class EngineSetupScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.return_to = "play_setup"
        self.probe = EngineProbe()
        self.enter_t = 0.0
        self.pending_save = False
        self.note = ""
        self.input = TextInput(placeholder=r"C:\stockfish\stockfish-windows-x86-64-avx2.exe", on_submit=self._test)
        self.btn_browse = Button("Browse...", self._browse, font_size=17)
        self.btn_auto = Button("Auto-detect", self._auto, font_size=17)
        self.btn_test = Button("Test", self._test, font_size=17)
        self.btn_save = Button("Save", self._save, primary=True, font_size=19)
        self.btn_back = Button("Back", self._back, font_size=19)
        self._buttons = [self.btn_browse, self.btn_auto, self.btn_test, self.btn_save, self.btn_back]

    def on_enter(self):
        self.enter_t = 0.0
        self.pending_save = False
        self.note = ""
        configured = self.app.settings.get("stockfish_path") or ""
        self.input.set_text(configured)
        self.input.focus(False)
        self.probe.start(configured)
        for b in self._buttons:
            b.reset()

    # ------------------------------------------------------------- actions
    def _back(self):
        self.app.go_to(self.return_to)

    def _browse(self):
        path = browse_for_file("Pilih stockfish.exe")
        if path:
            self.input.set_text(path)
            self._test()
        else:
            self.note = "Dialog tidak tersedia/dibatalkan. Ketik atau paste path, atau drag & drop file ke jendela ini."

    def _auto(self):
        path = find_stockfish("")
        if path:
            self.input.set_text(path)
            self.note = ""
            self._test()
        else:
            self.probe.state, self.probe.message = "missing", "Stockfish tidak ditemukan di lokasi umum."

    def _test(self):
        text = self.input.text.strip()
        if not text:
            self._auto()
            return
        self.pending_save = False
        self.probe.check_path(text)

    def _save(self):
        text = self.input.text.strip()
        if not text:                                   # kosong = pakai deteksi otomatis
            self.app.settings.set("stockfish_path", "")
            self.app.engines.refresh()
            self._back()
            return
        self.pending_save = True
        self.probe.check_path(text)

    # --------------------------------------------------------------- events
    def handle_event(self, event):
        if event.type == pygame.DROPFILE:
            self.input.set_text(event.file)
            self._test()
            return
        if self.input.handle_event(event):
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and not self.input.focused:
            self._back()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.input.focus(False)
            return
        for b in self._buttons:
            b.handle_event(event)

    def update(self, dt):
        self.enter_t += dt
        self.input.update(dt)
        mp = pygame.mouse.get_pos()
        for b in self._buttons:
            b.update(dt, mp)
        if self.pending_save and self.probe.state in ("ok", "error", "missing"):
            self.pending_save = False
            if self.probe.state == "ok":
                self.app.settings.set("stockfish_path", self.probe.path)
                self.app.engines.refresh()
                self._back()

    # ----------------------------------------------------------------- draw
    def draw(self, surface):
        w, h = surface.get_size()
        p = ease_out_cubic(clamp(self.enter_t / 0.4))
        panel = pygame.Rect(0, 0, min(780, w - 60), min(560, h - 40))
        panel.center = (w // 2, h // 2 + int((1 - p) * 20))
        draw_soft_shadow(surface, panel, radius=24, spread=22, alpha=int(110 * p))
        draw_glass_panel(surface, panel, radius=24, fill=Colors.SECONDARY_BG, fill_alpha=int(235 * p), border_alpha=int(40 * p))
        x, inner_w = panel.x + 36, panel.w - 72
        draw_text(surface, "Engine Settings", get_font(34, True), Colors.TEXT_PRIMARY, (x, panel.y + 28), alpha=255 * p)

        # status
        st = self.probe.state
        color = {"ok": Colors.SUCCESS, "checking": Colors.ACCENT, "missing": Colors.DANGER, "error": Colors.DANGER}.get(
            st, Colors.TEXT_SECONDARY)
        y = panel.y + 84
        pygame.draw.circle(surface, color, (x + 7, y + 11), 7)
        msg = self.probe.message or "Belum diperiksa."
        for i, line in enumerate(wrap_text(msg, get_font(17, True), inner_w - 30)[:2]):
            draw_text(surface, line, get_font(17, True), color, (x + 24, y + i * 22))
        y += 58
        for i, line in enumerate(wrap_text(HELP, get_font(15), inner_w)):
            draw_text(surface, line, get_font(15), Colors.TEXT_SECONDARY, (x, y + i * 21), alpha=255 * p)
        y += 21 * len(wrap_text(HELP, get_font(15), inner_w)) + 18

        draw_text(surface, "Lokasi Stockfish (file .exe)", get_font(15, True), Colors.TEXT_PRIMARY, (x, y))
        self.input.rect = pygame.Rect(x, y + 26, inner_w, 46)
        self.input.draw(surface)
        y += 26 + 46 + 14
        bw = (inner_w - 2 * 12) // 3
        for i, b in enumerate((self.btn_browse, self.btn_auto, self.btn_test)):
            b.set_rect(pygame.Rect(x + i * (bw + 12), y, bw, 42))
            b.draw(surface, alpha=p)
        if self.note:
            for i, line in enumerate(wrap_text(self.note, get_font(14), inner_w)):
                draw_text(surface, line, get_font(14), Colors.ORANGE, (x, y + 52 + i * 19))
        by = panel.bottom - 36 - 48
        self.btn_back.set_rect(pygame.Rect(x, by, 150, 48))
        self.btn_save.set_rect(pygame.Rect(panel.right - 36 - 190, by, 190, 48))
        self.btn_back.draw(surface, alpha=p)
        self.btn_save.draw(surface, alpha=p)
