"""Komponen UI reusable: font, easing, panel kaca, teks, dan Button animasi."""
from __future__ import annotations

import math
from functools import lru_cache

import pygame

from audio.sound_manager import sfx
from core.constants import Colors

FONT_STACK = "segoeui,helveticaneue,inter,arial,dejavusans"


@lru_cache(maxsize=64)
def get_font(size: int, bold: bool = False) -> pygame.font.Font:
    return pygame.font.SysFont(FONT_STACK, size, bold=bold)


def clear_caches() -> None:
    """Bersihkan cache font/sprite (wajib setelah pygame.quit() bila pygame di-init ulang, mis. di tes)."""
    from animations.effects import make_glow, make_glow_add
    get_font.cache_clear()
    make_glow.cache_clear()
    make_glow_add.cache_clear()
    _SURF_CACHE.clear()


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(c1, c2, t: float):
    t = clamp(t)
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1[:3], c2[:3]))


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_out_back(t: float, overshoot: float = 1.70158) -> float:
    t = clamp(t) - 1
    return 1 + t * t * ((overshoot + 1) * t + overshoot)


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_in_out(t: float) -> float:
    t = clamp(t)
    return t * t * (3 - 2 * t)


def draw_text(surface, text, font, color, pos, anchor="topleft", alpha=255):
    img = font.render(text, True, color)
    if alpha < 255:
        img.set_alpha(int(alpha))
    rect = img.get_rect(**{anchor: pos})
    surface.blit(img, rect)
    return rect


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if font.size(trial)[0] <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


_SURF_CACHE: dict = {}


def _cached(key, builder):
    surf = _SURF_CACHE.get(key)
    if surf is None:
        if len(_SURF_CACHE) > 200:
            _SURF_CACHE.clear()
        surf = _SURF_CACHE[key] = builder()
    return surf


def blit_ring(dst, src, topleft, t: int) -> None:
    """Blit hanya cincin tepi setebal t piksel (bagian tengah dilewati karena tertutup objek lain)."""
    w, h = src.get_size()
    x, y = topleft
    if w <= 2 * t or h <= 2 * t:
        dst.blit(src, topleft)
        return
    dst.blit(src, (x, y), (0, 0, w, t))
    dst.blit(src, (x, y + h - t), (0, h - t, w, t))
    dst.blit(src, (x, y + t), (0, t, t, h - 2 * t))
    dst.blit(src, (x + w - t, y + t), (w - t, t, t, h - 2 * t))


def draw_glass_panel(surface, rect, radius=22, fill=Colors.SECONDARY_BG, fill_alpha=170,
                     border=(255, 255, 255), border_alpha=28, border_width=1, ring: int = 0):
    key = ("glass", rect.size, radius, tuple(fill), int(fill_alpha), tuple(border), int(border_alpha), border_width)

    def build():
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        local = layer.get_rect()
        pygame.draw.rect(layer, (*fill, int(fill_alpha)), local, border_radius=radius)
        pygame.draw.rect(layer, (*border, int(border_alpha)), local, width=border_width, border_radius=radius)
        return layer

    layer = _cached(key, build)
    if ring:
        blit_ring(surface, layer, rect.topleft, ring)
    else:
        surface.blit(layer, rect.topleft)


def draw_soft_shadow(surface, rect, radius=20, spread=14, color=(0, 0, 0), alpha=70, hollow=False):
    key = ("shadow", rect.size, radius, spread, tuple(color), int(alpha) // 4 * 4)

    def build():
        size = (rect.w + spread * 2, rect.h + spread * 2)
        layer = pygame.Surface(size, pygame.SRCALPHA)
        steps = 5
        for i in range(steps):
            grow = spread * (1 - i / steps)
            r = pygame.Rect(0, 0, rect.w + grow * 2, rect.h + grow * 2)
            r.center = (size[0] // 2, size[1] // 2)
            a = int(int(alpha) // 4 * 4 * (i + 1) / steps / 2.2)
            pygame.draw.rect(layer, (*color, a), r, border_radius=int(radius + grow))
        return layer

    layer = _cached(key, build)
    if hollow:
        blit_ring(surface, layer, (rect.x - spread, rect.y - spread), spread + radius + 4)
    else:
        surface.blit(layer, (rect.x - spread, rect.y - spread))


class Button:
    """Tombol dengan hover scale, transisi warna halus, dan feedback klik (ripple)."""

    def __init__(self, text: str, callback, primary: bool = False, font_size: int = 22):
        self.text = text
        self.callback = callback
        self.primary = primary
        self.font_size = font_size
        self.rect = pygame.Rect(0, 0, 320, 54)
        self.hover = 0.0
        self.press = 0.0
        self.pressed = False
        self.focused = False
        self.enabled = True
        self.ripples: list[list[float]] = []  # [x, y, age]

    def set_rect(self, rect: pygame.Rect) -> None:
        self.rect = rect

    def reset(self) -> None:
        self.hover = self.press = 0.0
        self.pressed = False
        self.ripples.clear()

    def activate(self) -> None:
        """Dipanggil dari keyboard: beri feedback klik lalu jalankan callback."""
        self.press = 1.0
        self.ripples.append([self.rect.w / 2, self.rect.h / 2, 0.0])
        if self.enabled:
            sfx.play("click")
            self.callback()

    def update(self, dt: float, mouse_pos) -> None:
        over = self.enabled and self.rect.collidepoint(mouse_pos)
        target = 1.0 if (over or self.focused) else 0.0
        self.hover += (target - self.hover) * min(1.0, dt * 14)
        self.press += ((1.0 if self.pressed else 0.0) - self.press) * min(1.0, dt * 24)
        for rp in self.ripples:
            rp[2] += dt
        self.ripples = [rp for rp in self.ripples if rp[2] < 0.5]

    def handle_event(self, event) -> bool:
        if not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.pressed = True
            self.ripples.append([event.pos[0] - self.rect.x, event.pos[1] - self.rect.y, 0.0])
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was_pressed = self.pressed
            self.pressed = False
            if was_pressed and self.rect.collidepoint(event.pos):
                sfx.play("click")
                self.callback()
                return True
        return False

    def draw(self, surface, alpha: float = 1.0, offset=(0, 0)) -> None:
        if not self.enabled:
            alpha *= 0.38
        h = ease_in_out(self.hover)
        scale = 1.0 + 0.035 * h - 0.045 * self.press
        w, hh = int(self.rect.w * scale), int(self.rect.h * scale)
        r = pygame.Rect(0, 0, w, hh)
        r.center = (self.rect.centerx + offset[0], self.rect.centery + offset[1])

        if self.primary:
            draw_soft_shadow(surface, r, radius=16, spread=18, color=Colors.ACCENT,
                             alpha=int((50 + 70 * h) * alpha))
            fill = lerp_color(Colors.ACCENT, Colors.ACCENT_LIGHT, h)
            border = lerp_color(Colors.ACCENT, Colors.ACCENT_LIGHT, h)
            text_color = Colors.BACKGROUND
            fill_alpha = 255
        else:
            fill = lerp_color(Colors.SECONDARY_BG, Colors.PANEL_HOVER, h)
            border = lerp_color((60, 68, 88), Colors.ACCENT, h)
            text_color = lerp_color(Colors.TEXT_PRIMARY, Colors.ACCENT_LIGHT, h)
            fill_alpha = 215

        layer = pygame.Surface(r.size, pygame.SRCALPHA)
        local = layer.get_rect()
        pygame.draw.rect(layer, (*fill, fill_alpha), local, border_radius=16)
        pygame.draw.rect(layer, (*border, 255), local, width=1 if not self.primary else 0, border_radius=16)

        # aksen kiri yang tumbuh saat hover (hanya tombol sekunder)
        if not self.primary and h > 0.02:
            bar_h = int(local.h * 0.5 * h)
            bar = pygame.Rect(0, 0, 4, max(2, bar_h))
            bar.midleft = (0, local.centery)
            pygame.draw.rect(layer, (*Colors.ACCENT, 255), bar, border_radius=2)

        # ripple klik, dipotong mengikuti bentuk tombol
        if self.ripples:
            ripple = pygame.Surface(r.size, pygame.SRCALPHA)
            for rx, ry, age in self.ripples:
                p = age / 0.5
                color = Colors.BACKGROUND if self.primary else Colors.ACCENT
                pygame.draw.circle(ripple, (*color, int(90 * (1 - p))), (int(rx * scale), int(ry * scale)),
                                   int(10 + p * r.w * 0.7))
            mask = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=16)
            ripple.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            layer.blit(ripple, (0, 0))

        font = get_font(self.font_size, bold=self.primary)
        img = font.render(self.text, True, text_color)
        layer.blit(img, img.get_rect(center=local.center))

        if alpha < 1.0:
            layer.set_alpha(int(255 * clamp(alpha)))
        surface.blit(layer, r.topleft)


def get_clipboard_text() -> str:
    """Teks dari clipboard sistem (tkinter bila ada, jika tidak pygame.scrap)."""
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        try:
            return root.clipboard_get()
        finally:
            root.destroy()
    except Exception:
        pass
    try:
        pygame.scrap.init()
        data = pygame.scrap.get(pygame.SCRAP_TEXT)
        if data:
            return data.decode("utf-8", "ignore").rstrip("\x00")
    except Exception:
        pass
    return ""


class TextInput:
    """Kolom teks satu baris: ketik, backspace/delete, panah, home/end, Ctrl+V, Ctrl+A, klik untuk posisi kursor."""

    def __init__(self, text: str = "", placeholder: str = "", font_size: int = 17, on_submit=None,
                 max_len: int | None = None):
        self.max_len = max_len
        self.text = text
        self.placeholder = placeholder
        self.font_size = font_size
        self.on_submit = on_submit
        self.rect = pygame.Rect(0, 0, 400, 46)
        self.focused = False
        self.caret = len(text)
        self.select_all = False
        self.blink = 0.0
        self.focus_anim = 0.0

    def set_text(self, text: str) -> None:
        self.text = text
        self.caret = len(text)
        self.select_all = False

    def focus(self, value: bool = True) -> None:
        if value and not self.focused:
            try:
                pygame.key.start_text_input()
            except pygame.error:
                pass
        self.focused = value
        self.blink = 0.0

    def _insert(self, s: str) -> None:
        s = "".join(ch for ch in s if ch.isprintable())
        if not s:
            return
        if self.select_all:
            self.text, self.caret, self.select_all = "", 0, False
        if self.max_len is not None:
            s = s[:max(0, self.max_len - len(self.text))]
        self.text = self.text[:self.caret] + s + self.text[self.caret:]
        self.caret += len(s)

    def handle_event(self, event) -> bool:
        font = get_font(self.font_size)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            inside = self.rect.collidepoint(event.pos)
            self.focus(inside)
            if inside:
                self.select_all = False
                x = event.pos[0] - self.rect.x - 14 + self._offset()
                best, best_d = 0, 1e9
                for i in range(len(self.text) + 1):
                    d = abs(font.size(self.text[:i])[0] - x)
                    if d < best_d:
                        best, best_d = i, d
                self.caret = best
            return inside
        if not self.focused:
            return False
        if event.type == pygame.TEXTINPUT:
            self._insert(event.text)
            return True
        if event.type == pygame.KEYDOWN:
            ctrl = bool(event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META))
            k = event.key
            if ctrl and k == pygame.K_v:
                self._insert(get_clipboard_text().replace("\r", "").replace("\n", ""))
            elif ctrl and k == pygame.K_a:
                self.select_all = True
            elif k == pygame.K_BACKSPACE:
                if self.select_all:
                    self.text, self.caret, self.select_all = "", 0, False
                elif self.caret > 0:
                    self.text = self.text[:self.caret - 1] + self.text[self.caret:]
                    self.caret -= 1
            elif k == pygame.K_DELETE:
                if self.select_all:
                    self.text, self.caret, self.select_all = "", 0, False
                else:
                    self.text = self.text[:self.caret] + self.text[self.caret + 1:]
            elif k == pygame.K_LEFT:
                self.caret, self.select_all = max(0, self.caret - 1), False
            elif k == pygame.K_RIGHT:
                self.caret, self.select_all = min(len(self.text), self.caret + 1), False
            elif k == pygame.K_HOME:
                self.caret, self.select_all = 0, False
            elif k == pygame.K_END:
                self.caret, self.select_all = len(self.text), False
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.on_submit:
                    self.on_submit()
            else:
                return False
            self.blink = 0.0
            return True
        return False

    def _offset(self) -> int:
        font = get_font(self.font_size)
        caret_x = font.size(self.text[:self.caret])[0]
        return max(0, caret_x - (self.rect.w - 28) + 6)

    def update(self, dt: float) -> None:
        self.blink += dt
        self.focus_anim += ((1.0 if self.focused else 0.0) - self.focus_anim) * min(1.0, dt * 14)

    def draw(self, surface) -> None:
        r = self.rect
        pygame.draw.rect(surface, (22, 27, 40), r, border_radius=12)
        pygame.draw.rect(surface, lerp_color((70, 80, 104), Colors.ACCENT, self.focus_anim), r,
                         width=2 if self.focused else 1, border_radius=12)
        font = get_font(self.font_size)
        clip = surface.get_clip()
        inner = r.inflate(-24, -8)
        surface.set_clip(inner)
        off = self._offset()
        if self.text:
            if self.select_all and self.focused:
                w = font.size(self.text)[0]
                pygame.draw.rect(surface, (*Colors.ACCENT, ), pygame.Rect(r.x + 14 - off, r.y + 9, w, r.h - 18),
                                 border_radius=4)
            img = font.render(self.text, True, Colors.BACKGROUND if (self.select_all and self.focused)
                              else Colors.TEXT_PRIMARY)
            surface.blit(img, (r.x + 14 - off, r.centery - img.get_height() // 2))
        else:
            img = font.render(self.placeholder, True, Colors.TEXT_SECONDARY)
            surface.blit(img, (r.x + 14, r.centery - img.get_height() // 2))
        if self.focused and not self.select_all and int(self.blink * 2) % 2 == 0:
            cx = r.x + 14 + font.size(self.text[:self.caret])[0] - off
            pygame.draw.line(surface, Colors.ACCENT, (cx, r.y + 11), (cx, r.bottom - 11), 2)
        surface.set_clip(clip)


def browse_for_file(title: str = "Pilih file") -> str | None:
    """Dialog pilih file bawaan sistem (tkinter). None bila dibatalkan atau tkinter tidak tersedia."""
    try:
        import tkinter
        from tkinter import filedialog
    except Exception:
        return None
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title=title, filetypes=[("Program", "*.exe"), ("Semua file", "*.*")])
        root.destroy()
        return path or None
    except Exception:
        return None


class Toggle:
    """Saklar on/off dengan label + deskripsi. Klik di mana saja pada barisnya untuk mengubah."""

    def __init__(self, label: str, value: bool = False, description: str = "", on_change=None):
        self.label, self.value, self.description, self.on_change = label, value, description, on_change
        self.rect = pygame.Rect(0, 0, 400, 56)
        self.anim = 1.0 if value else 0.0
        self.hover = 0.0

    def set(self, value: bool) -> None:
        self.value = value

    def handle_event(self, event) -> bool:
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.rect.collidepoint(event.pos):
            self.value = not self.value
            sfx.play("click")
            if self.on_change:
                self.on_change(self.value)
            return True
        return False

    def update(self, dt: float, mouse_pos) -> None:
        self.anim += ((1.0 if self.value else 0.0) - self.anim) * min(1.0, dt * 16)
        self.hover += ((1.0 if self.rect.collidepoint(mouse_pos) else 0.0) - self.hover) * min(1.0, dt * 14)

    def draw(self, surface) -> None:
        r = self.rect
        draw_glass_panel(surface, r, radius=14, fill=lerp_color((26, 32, 48), Colors.PANEL_HOVER, self.hover),
                         fill_alpha=230, border_alpha=int(26 + 60 * self.hover))
        draw_text(surface, self.label, get_font(17, True), Colors.TEXT_PRIMARY, (r.x + 16, r.y + 9))
        if self.description:
            draw_text(surface, self.description, get_font(13), Colors.TEXT_SECONDARY, (r.x + 16, r.y + 32))
        sw = pygame.Rect(0, 0, 52, 28)
        sw.midright = (r.right - 16, r.centery)
        pygame.draw.rect(surface, lerp_color((55, 62, 84), Colors.ACCENT, ease_in_out(self.anim)), sw, border_radius=14)
        knob_x = sw.x + 14 + int(24 * ease_in_out(self.anim))
        pygame.draw.circle(surface, (244, 244, 245), (knob_x, sw.centery), 11)
