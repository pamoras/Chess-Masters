"""Efek visual: background animasi (gradient, cahaya, partikel) dan ilustrasi bidak 3D-style."""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

from core.constants import Colors


# ---------------------------------------------------------------- glow helpers
@lru_cache(maxsize=32)
def make_glow(radius: int, color: tuple, max_alpha: int) -> pygame.Surface:
    """Sprite cahaya radial lembut. Dibuat kecil lalu di-upscale agar cepat."""
    base_r = 96
    base = pygame.Surface((base_r * 2, base_r * 2), pygame.SRCALPHA)
    for i in range(base_r, 0, -1):
        a = int(max_alpha * (1 - i / base_r) ** 2)
        pygame.draw.circle(base, (*color, a), (base_r, base_r), i)
    size = max(2, radius * 2)
    return pygame.transform.smoothscale(base, (size, size)) if size != base_r * 2 else base


@lru_cache(maxsize=32)
def make_glow_add(radius: int, color: tuple, strength: int) -> pygame.Surface:
    """Cahaya radial untuk blend ADDITIVE (RGB tanpa alpha) - jauh lebih cepat daripada blit alpha."""
    base_r = 96
    base = pygame.Surface((base_r * 2, base_r * 2))
    for i in range(base_r, 0, -1):
        k = (strength / 255.0) * (1 - i / base_r) ** 2
        pygame.draw.circle(base, tuple(int(c * k) for c in color), (base_r, base_r), i)
    size = max(2, radius * 2)
    return pygame.transform.smoothscale(base, (size, size)) if size != base_r * 2 else base


def make_gradient(size, top, bottom) -> pygame.Surface:
    w, h = size
    surf = pygame.Surface(size)
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        pygame.draw.line(surf, c, (0, y), (w, y))
    return surf


# ------------------------------------------------------------------- particles
class ParticleSystem:
    def __init__(self, size, seed: int | None = None):
        self.rng = random.Random(seed)
        self.t = 0.0
        self.resize(size)

    def resize(self, size) -> None:
        self.size = size
        w, h = size
        count = max(30, int(w * h / 15000))
        self.sprites = {}
        for r in (3, 4, 6, 9):
            for name, col in (("gold", Colors.ACCENT), ("pale", (220, 228, 240))):
                self.sprites[(r, name)] = make_glow(r * 3, col, 255)
        self.particles = []
        for _ in range(count):
            r = self.rng.choice((3, 3, 4, 4, 6, 9))
            self.particles.append({
                "x": self.rng.uniform(0, w), "y": self.rng.uniform(0, h),
                "vx": self.rng.uniform(-6, 6), "vy": self.rng.uniform(-18, -4),
                "r": r, "kind": "gold" if self.rng.random() < 0.65 else "pale",
                "phase": self.rng.uniform(0, math.tau), "speed": self.rng.uniform(0.6, 1.8),
                "alpha": self.rng.uniform(70, 170),
            })

    def update(self, dt: float) -> None:
        self.t += dt
        w, h = self.size
        for p in self.particles:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if p["y"] < -20:
                p["y"] = h + 20
                p["x"] = self.rng.uniform(0, w)
            if p["x"] < -20:
                p["x"] = w + 20
            elif p["x"] > w + 20:
                p["x"] = -20

    def draw(self, surface: pygame.Surface, parallax=(0.0, 0.0)) -> None:
        for p in self.particles:
            sprite = self.sprites[(p["r"], p["kind"])]
            tw = 0.55 + 0.45 * math.sin(self.t * p["speed"] + p["phase"])
            sprite.set_alpha(int(p["alpha"] * tw))
            depth = p["r"] / 9.0
            x = p["x"] + parallax[0] * depth * 28
            y = p["y"] + parallax[1] * depth * 28
            surface.blit(sprite, sprite.get_rect(center=(int(x), int(y))))


class AnimatedBackground:
    """Gradient gelap + cahaya bergerak lambat + partikel. Dipakai bersama oleh semua layar."""

    def __init__(self, size):
        self.t = 0.0
        self.resize(size)

    def resize(self, size) -> None:
        self.size = size
        self.gradient = make_gradient(size, Colors.BACKGROUND, (22, 27, 40))
        self.particles = ParticleSystem(size)

    def update(self, dt: float) -> None:
        self.t += dt
        self.particles.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        w, h = self.size
        surface.blit(self.gradient, (0, 0))
        mx, my = pygame.mouse.get_pos()
        par = ((mx - w / 2) / max(1, w), (my - h / 2) / max(1, h))
        t = self.t
        glows = [
            (make_glow_add(int(h * 0.65), Colors.ACCENT, 62), w * 0.74 + math.sin(t * 0.15) * 60, h * 0.42 + math.cos(t * 0.12) * 40),
            (make_glow_add(int(h * 0.70), (70, 110, 190), 55), w * 0.16 + math.cos(t * 0.10) * 70, h * 0.88 + math.sin(t * 0.13) * 30),
            (make_glow_add(int(h * 0.50), (120, 144, 120), 48), w * 0.50 + math.sin(t * 0.09) * 90, h * 0.05),
        ]
        for sprite, x, y in glows:
            surface.blit(sprite, sprite.get_rect(center=(int(x), int(y))), special_flags=pygame.BLEND_RGB_ADD)
        self.particles.draw(surface, par)


# --------------------------------------------------------- 3D-style chess pieces
# Profil "lathe": tiap bagian = (dx, [(y, setengah_lebar), ...]) dengan y 0..100 (atas -> bawah).
PIECE_PROFILES = {
    "king": [
        (0, [(0, 3.2), (18, 3.2)]),
        (0, [(6, 11), (12, 11)]),
        (0, [(18, 5), (21, 9), (26, 12), (31, 13.5), (34, 12), (36, 9.5)]),
        (0, [(35, 11), (37, 15), (41, 15), (43, 11)]),
        (0, [(42, 9), (52, 8.5), (64, 11), (74, 15), (82, 18.5), (86, 21)]),
        (0, [(84, 22), (88, 25), (93, 25), (96, 28), (100, 28)]),
    ],
    "pawn": [
        (0, [(6, 0.5), (9, 6), (13, 9), (18, 10), (23, 9), (27, 6.5)]),
        (0, [(26, 7), (28, 12), (31, 12), (33, 7)]),
        (0, [(32, 6.5), (46, 8), (62, 12), (74, 16), (82, 20), (86, 22)]),
        (0, [(84, 23), (88, 26), (93, 26), (96, 28), (100, 28)]),
    ],
    "rook": [
        (-10, [(8, 4), (22, 4)]),
        (0, [(8, 4), (22, 4)]),
        (10, [(8, 4), (22, 4)]),
        (0, [(20, 14), (25, 14), (27, 11)]),
        (0, [(26, 11), (40, 10.5), (62, 11), (72, 15), (80, 19), (86, 21)]),
        (0, [(84, 22), (88, 25), (93, 25), (96, 28), (100, 28)]),
    ],
}

PIECE_COLORS = {
    "ivory": (236, 224, 204),
    "slate": (86, 102, 124),
}

_LIGHT = (-0.55, 0.835)  # arah cahaya (x, z) dari kiri-atas


def _interp(points, y):
    for (y0, w0), (y1, w1) in zip(points, points[1:]):
        if y0 <= y <= y1:
            return w0 if y1 == y0 else w0 + (w1 - w0) * (y - y0) / (y1 - y0)
    return 0.0


def render_piece(kind: str, base, height_px: int = 360, supersample: int = 2) -> pygame.Surface:
    parts = PIECE_PROFILES[kind]
    s = height_px * supersample / 100.0
    max_extent = max(abs(dx) + max(w for _, w in pts) for dx, pts in parts)
    W = int((max_extent * 2 + 6) * s)
    H = int(height_px * supersample + 4 * s)
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    cx = W // 2
    step = max(2, supersample)
    for dx, pts in parts:
        y0, y1 = int(pts[0][0] * s), int(pts[-1][0] * s)
        centre = cx + dx * s
        for py in range(y0, y1):
            hw = _interp(pts, py / s) * s
            if hw < 0.6:
                continue
            for x in range(int(centre - hw), int(centre + hw), step):
                u = max(-1.0, min(1.0, (x + step / 2 - centre) / hw))
                nz = math.sqrt(1 - u * u)
                b = max(0.0, u * _LIGHT[0] + nz * _LIGHT[1])
                shade = 0.26 + 0.74 * b
                spec = (b ** 28) * 0.5
                col = tuple(min(255, int(c * shade + 255 * spec)) for c in base)
                pygame.draw.line(surf, col, (x, py), (x + step - 1, py))
    return pygame.transform.smoothscale(surf, (W // supersample, H // supersample))


class PieceArt:
    """Cache sprite bidak 3D-style pada berbagai ukuran."""

    def __init__(self):
        self._masters: dict[tuple, pygame.Surface] = {}
        self._scaled: dict[tuple, pygame.Surface] = {}

    def get(self, kind: str, color: str, height: int) -> pygame.Surface:
        key = (kind, color, height)
        if key in self._scaled:
            return self._scaled[key]
        mkey = (kind, color)
        if mkey not in self._masters:
            self._masters[mkey] = render_piece(kind, PIECE_COLORS[color], 360)
        master = self._masters[mkey]
        scale = height / 360.0
        size = (max(2, int(master.get_width() * scale)), max(2, int(master.get_height() * scale)))
        if len(self._scaled) > 30:
            self._scaled.clear()
        sprite = pygame.transform.smoothscale(master, size)
        self._scaled[key] = sprite
        return sprite
