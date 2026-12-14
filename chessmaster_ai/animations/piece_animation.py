"""Sistem animasi papan. Murni lapisan visual: status permainan sudah berubah SEBELUM animasi dibuat,
sehingga animasi tidak pernah memengaruhi validasi langkah."""
from __future__ import annotations

import math
import random

import chess
import pygame

from core.constants import Colors
from ui.components import clamp, ease_in_out_cubic, ease_out_back, ease_out_cubic

PIECE_SCALE = 0.94


class Anim:
    is_fx = False  # efek visual murni (tidak menahan overlay hasil)

    def __init__(self, delay: float = 0.0):
        self.delay = delay
        self.appear_at = 0.0   # tidak digambar sebelum waktu ini (untuk animasi berantai)
        self.elapsed = 0.0
        self.done = False
        self.on_done: list = []

    def hides(self) -> set[int]:
        return set()

    def update(self, dt: float) -> None:
        self.elapsed += dt
        if self.elapsed >= self.delay + self.duration:
            self.done = True

    @property
    def p(self) -> float:
        """Progres 0..1 setelah delay (negatif-clamp ke 0)."""
        return clamp((self.elapsed - self.delay) / self.duration)

    @property
    def waiting(self) -> bool:
        return self.elapsed < self.delay

    def draw_piece(self, surface, board) -> None: ...
    def draw_fx(self, surface, board) -> None: ...


class MoveAnim(Anim):
    """Bidak meluncur dari src ke dst dengan easing; sedikit terangkat + bayangan."""

    def __init__(self, piece: chess.Piece, src: int, dst: int, duration: float, delay: float = 0.0,
                 hide: int | None = None, lift: float = 0.08):
        super().__init__(delay)
        self.piece, self.src, self.dst, self.duration = piece, src, dst, duration
        self.hide, self.lift = hide, lift

    def hides(self):
        return {self.hide} if self.hide is not None and not self.done else set()

    def draw_piece(self, surface, board):
        if self.elapsed < self.appear_at:
            return
        e = ease_in_out_cubic(self.p)
        a = board.square_rect(self.src).center
        b = board.square_rect(self.dst).center
        x, y = a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e
        arc = math.sin(math.pi * self.p)
        scale = 1.0 + self.lift * arc
        size = int(board.sq * PIECE_SCALE * scale)
        if arc > 0.02:
            sh = pygame.Surface((int(board.sq * 0.75), int(board.sq * 0.2)), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (0, 0, 0, int(70 * arc)), sh.get_rect())
            surface.blit(sh, sh.get_rect(center=(x, y + board.sq * (0.34 + 0.08 * arc))))
        sprite = board.pieces.get_uncached(self.piece, size)
        surface.blit(sprite, sprite.get_rect(center=(int(x), int(y - board.sq * 0.06 * arc))))


class FadeAnim(Anim):
    """Bidak yang dimakan memudar (fade-out + membesar sedikit). Mode fade_in dipakai saat Undo."""

    def __init__(self, piece: chess.Piece, sq: int, duration: float = 0.30, delay: float = 0.0,
                 fade_in: bool = False):
        super().__init__(delay)
        self.piece, self.sq, self.duration, self.fade_in = piece, sq, duration, fade_in

    def hides(self):
        return {self.sq} if self.fade_in and not self.done else set()

    def draw_piece(self, surface, board):
        if self.elapsed < self.appear_at:
            return
        e = ease_out_cubic(self.p)
        if self.fade_in:
            if self.waiting:
                return
            alpha, scale = 255 * e, 1.25 - 0.25 * e
        else:
            alpha, scale = 255 * (1 - e), 1.0 + 0.25 * e
        sprite = board.pieces.get_uncached(self.piece, int(board.sq * PIECE_SCALE * scale))
        sprite.set_alpha(int(alpha))
        surface.blit(sprite, sprite.get_rect(center=board.square_rect(self.sq).center))


class PromotionPop(Anim):
    """Pion berubah menjadi bidak baru: pion memudar, bidak baru muncul membesar dengan overshoot."""

    def __init__(self, sq: int, old: chess.Piece, new: chess.Piece, duration: float = 0.46):
        super().__init__(0.0)
        self.sq, self.old, self.new, self.duration = sq, old, new, duration

    def hides(self):
        return {self.sq} if not self.done else set()

    def draw_piece(self, surface, board):
        center = board.square_rect(self.sq).center
        base = board.sq * PIECE_SCALE
        fade_old = clamp(1 - self.p * 3)
        if fade_old > 0:
            spr = board.pieces.get_uncached(self.old, int(base * (1 + 0.2 * (1 - fade_old))))
            spr.set_alpha(int(255 * fade_old))
            surface.blit(spr, spr.get_rect(center=center))
        s = 0.35 + 0.65 * ease_out_back(self.p)
        spr = board.pieces.get_uncached(self.new, int(base * s))
        spr.set_alpha(int(255 * clamp(self.p * 3)))
        surface.blit(spr, spr.get_rect(center=center))


class Burst(Anim):
    """Efek kecil: cincin yang mengembang + percikan partikel di sebuah kotak."""
    is_fx = True

    def __init__(self, sq: int, color=Colors.ACCENT, delay: float = 0.0, count: int = 12,
                 duration: float = 0.5, seed: int | None = None):
        super().__init__(delay)
        self.sq, self.color, self.duration = sq, color, duration
        rng = random.Random(seed if seed is not None else sq * 31 + count)
        self.parts = [(rng.uniform(0, math.tau), rng.uniform(0.9, 2.1), rng.uniform(2.0, 4.2)) for _ in range(count)]

    def draw_fx(self, surface, board):
        if self.waiting:
            return
        t = self.p
        sq = board.sq
        size = sq * 3
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        c = (size // 2, size // 2)
        e = ease_out_cubic(t)
        pygame.draw.circle(layer, (*self.color, int(210 * (1 - t))), c, int(sq * (0.2 + 0.6 * e)),
                           width=max(2, int(sq * 0.07 * (1 - t) + 1)))
        for ang, speed, r in self.parts:
            d = sq * speed * 0.55 * e
            pos = (c[0] + math.cos(ang) * d, c[1] + math.sin(ang) * d)
            pygame.draw.circle(layer, (*self.color, int(255 * (1 - t))), pos, max(1, r * (1 - t * 0.7) * sq / 64))
        surface.blit(layer, layer.get_rect(center=board.square_rect(self.sq).center))


class Ripple(Anim):
    """Riak merah yang memancar dari raja yang terkena check/checkmate."""
    is_fx = True

    def __init__(self, sq: int, color=Colors.DANGER, delay: float = 0.0, rings: int = 2, duration: float = 0.85):
        super().__init__(delay)
        self.sq, self.color, self.rings = sq, color, rings
        self.duration = duration + 0.18 * (rings - 1)
        self.ring_time = duration

    def draw_fx(self, surface, board):
        if self.waiting:
            return
        sq = board.sq
        size = int(sq * 4)
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        c = (size // 2, size // 2)
        t_abs = self.elapsed - self.delay
        for i in range(self.rings):
            t = clamp((t_abs - 0.18 * i) / self.ring_time)
            if 0 < t < 1:
                pygame.draw.circle(layer, (*self.color, int(230 * (1 - t) ** 1.5)), c,
                                   int(sq * (0.35 + 1.5 * ease_out_cubic(t))), width=max(2, int(sq * 0.08 * (1 - t))))
        surface.blit(layer, layer.get_rect(center=board.square_rect(self.sq).center))


class AnimationManager:
    def __init__(self):
        self.anims: list[Anim] = []
        self.enabled = True

    def add(self, *anims: Anim) -> None:
        if self.enabled:
            self.anims.extend(anims)

    def clear(self) -> None:
        self.anims.clear()

    def busy(self) -> bool:
        """True selama ada animasi bidak (efek murni tidak dihitung)."""
        return any(not a.is_fx and not a.done for a in self.anims)

    def update(self, dt: float) -> None:
        for a in list(self.anims):
            a.update(dt)
            if a.done:
                for cb in a.on_done:
                    cb(self)
                a.on_done = []
        self.anims = [a for a in self.anims if not a.done]

    def hidden(self) -> set[int]:
        out: set[int] = set()
        for a in self.anims:
            out |= a.hides()
        return out

    def draw_pieces(self, surface, board) -> None:
        for a in self.anims:
            if not a.is_fx:
                a.draw_piece(surface, board)

    def draw_fx(self, surface, board) -> None:
        for a in self.anims:
            if a.is_fx:
                a.draw_fx(surface, board)


def build_move_animations(rec, reverse: bool = False, check_sq: int | None = None, mate: bool = False) -> list[Anim]:
    """Susun animasi untuk satu langkah (maju) atau pembatalannya (reverse=True)."""
    m = rec.move
    src, dst = (m.to_square, m.from_square) if reverse else (m.from_square, m.to_square)
    dist = max(abs(chess.square_file(m.to_square) - chess.square_file(m.from_square)),
               abs(chess.square_rank(m.to_square) - chess.square_rank(m.from_square)))
    knight = rec.moved is not None and rec.moved.piece_type == chess.KNIGHT
    dur = 0.30 if knight else min(0.42, 0.16 + 0.035 * dist)
    anims: list[Anim] = []

    main = MoveAnim(rec.moved, src, dst, dur, hide=dst, lift=0.16 if knight else 0.08)
    anims.append(main)

    if rec.rook_move:  # rokade: benteng ikut bergerak
        rf, rt = rec.rook_move
        if reverse:
            rf, rt = rt, rf
        anims.append(MoveAnim(chess.Piece(chess.ROOK, rec.mover), rf, rt, dur, delay=0.04, hide=rt, lift=0.05))

    if rec.captured is not None and rec.captured_sq is not None:
        if reverse:
            anims.append(FadeAnim(rec.captured, rec.captured_sq, 0.30, delay=dur * 0.5, fade_in=True))
        else:
            anims.append(FadeAnim(rec.captured, rec.captured_sq, 0.30, delay=dur * 0.62))
            anims.append(Burst(rec.captured_sq, Colors.ACCENT_LIGHT, delay=dur * 0.88, count=12))

    if not reverse and rec.promotion is not None:
        def spawn_pop(mgr, _rec=rec, _dst=dst):
            mgr.add(PromotionPop(_dst, _rec.moved, _rec.promotion), Burst(_dst, Colors.ACCENT, count=18, duration=0.6))
        main.on_done.append(spawn_pop)

    if not reverse and check_sq is not None:
        anims.append(Ripple(check_sq, delay=dur * 0.9, rings=3 if mate else 2))
    return anims


def build_sequence_animations(recs, reverse: bool = False, check_sq: int | None = None,
                              mate: bool = False) -> list[Anim]:
    """Animasi berurutan untuk beberapa langkah (Undo/Redo satu giliran penuh di mode AI).
    `recs` harus berurutan sesuai arah animasi: untuk reverse, langkah terakhir lebih dulu."""
    anims: list[Anim] = []
    offset = 0.0
    for i, rec in enumerate(recs):
        last = i == len(recs) - 1
        group = build_move_animations(rec, reverse, check_sq if (last and not reverse) else None,
                                      mate and last and not reverse)
        for a in group:
            a.delay += offset
            a.appear_at = offset
        anims.extend(group)
        offset += group[0].duration
    return anims
