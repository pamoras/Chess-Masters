"""Widget papan catur: render, klik-klik, drag-and-drop, highlight, flip, dan modal promosi."""
from __future__ import annotations

import math

import chess
import pygame

from animations.effects import make_glow
from animations.piece_animation import AnimationManager, PIECE_SCALE
from core.chess_game import ChessGame
from core.chess_rules import PROMOTION_CHOICES
from core.constants import ASSETS_DIR, BOARD_THEMES, Colors
from ui.components import (get_font, clamp, ease_out_back, ease_out_cubic, draw_glass_panel, draw_text,
                           lerp_color)

DRAG_THRESHOLD = 6
PROMO_NAMES = {chess.QUEEN: "Queen", chess.ROOK: "Rook", chess.BISHOP: "Bishop", chess.KNIGHT: "Knight"}


class PieceSet:
    """Memuat PNG bidak dan meng-cache hasil skala per ukuran."""

    def __init__(self, theme: str = "cburnett"):
        theme = {"default": "cburnett"}.get(theme, theme)
        if not (ASSETS_DIR / "pieces" / theme).is_dir():
            theme = "cburnett"
        self.theme = theme
        self._master: dict[str, pygame.Surface] = {}
        self._cache: dict[tuple[str, int], pygame.Surface] = {}

    @staticmethod
    def key(piece: chess.Piece) -> str:
        return ("w" if piece.color == chess.WHITE else "b") + piece.symbol().upper()

    def _load(self, key: str) -> pygame.Surface:
        if key not in self._master:
            path = ASSETS_DIR / "pieces" / self.theme / f"{key}.png"
            try:
                self._master[key] = pygame.image.load(str(path)).convert_alpha()
            except (pygame.error, FileNotFoundError):
                self._master[key] = self._fallback(key)
        return self._master[key]

    @staticmethod
    def _fallback(key: str) -> pygame.Surface:
        surf = pygame.Surface((256, 256), pygame.SRCALPHA)
        fill = (240, 240, 240) if key[0] == "w" else (40, 40, 48)
        pygame.draw.circle(surf, fill, (128, 128), 100)
        pygame.draw.circle(surf, (120, 120, 120), (128, 128), 100, 6)
        img = get_font(120, True).render(key[1], True, (120, 120, 120))
        surf.blit(img, img.get_rect(center=(128, 128)))
        return surf

    def get_uncached(self, piece: chess.Piece, size: int) -> pygame.Surface:
        """Sprite baru tiap panggilan (untuk animasi yang ukurannya berubah tiap frame; aman di-set_alpha)."""
        return pygame.transform.smoothscale(self._load(self.key(piece)), (max(2, size), max(2, size)))

    def get(self, piece: chess.Piece, size: int) -> pygame.Surface:
        key = self.key(piece)
        ck = (key, size)
        if ck not in self._cache:
            if len(self._cache) > 80:
                self._cache.clear()
            self._cache[ck] = pygame.transform.smoothscale(self._load(key), (size, size))
        return self._cache[ck]


class ChessBoard:
    def __init__(self, game: ChessGame, on_move, piece_theme: str = "cburnett", board_theme: str = "classic"):
        self.game = game
        self.on_move = on_move               # callback(chess.Move)
        self.pieces = PieceSet(piece_theme)
        self.theme = BOARD_THEMES.get(board_theme, BOARD_THEMES["classic"])
        self.rect = pygame.Rect(0, 0, 512, 512)
        self.sq = 64
        self.flipped = False
        self.interactive = True
        self.animator = AnimationManager()
        self.hidden_squares: set[int] = set()   # kotak yang bidaknya sedang digambar oleh animasi
        self.t = 0.0

        self.selected: int | None = None
        self.targets: dict[int, list[chess.Move]] = {}
        self.press_sq: int | None = None
        self.press_pos = (0, 0)
        self.dragging = False
        self.drag_pos = (0, 0)
        self._deselect_on_release = False
        self.hover_sq: int | None = None
        self.hint: tuple[int, int] | None = None   # (dari, ke) saran langkah dari engine
        self.on_illegal = None                     # dipanggil saat bidak dilepas di kotak yang tidak legal
        self.show_san = False                      # Practice Mode: tooltip notasi SAN di kotak tujuan

        self.promotion: dict | None = None
        self._surf_cache: dict = {}
        self._cursor_hand = False

    # ------------------------------------------------------------- geometry
    def set_rect(self, rect: pygame.Rect) -> None:
        self.rect = rect
        new_sq = rect.w // 8
        if new_sq != self.sq:
            self._surf_cache.clear()
        self.sq = new_sq

    def square_rect(self, sq: int) -> pygame.Rect:
        f, r = chess.square_file(sq), chess.square_rank(sq)
        col = 7 - f if self.flipped else f
        row = r if self.flipped else 7 - r
        return pygame.Rect(self.rect.x + col * self.sq, self.rect.y + row * self.sq, self.sq, self.sq)

    def pos_to_square(self, pos) -> int | None:
        x, y = pos[0] - self.rect.x, pos[1] - self.rect.y
        if not (0 <= x < self.sq * 8 and 0 <= y < self.sq * 8):
            return None
        col, row = int(x // self.sq), int(y // self.sq)
        f = 7 - col if self.flipped else col
        r = row if self.flipped else 7 - row
        return chess.square(f, r)

    def set_themes(self, piece_theme: str | None = None, board_theme: str | None = None) -> None:
        """Ganti tema bidak/papan saat game berjalan."""
        if piece_theme is not None:
            self.pieces = PieceSet(piece_theme)
        if board_theme is not None:
            self.theme = BOARD_THEMES.get(board_theme, BOARD_THEMES["classic"])
        self._surf_cache.clear()

    def flip(self) -> None:
        self.flipped = not self.flipped

    # ------------------------------------------------------------ selection
    def clear_selection(self) -> None:
        self.selected = None
        self.targets = {}
        self._end_drag()

    def _end_drag(self) -> None:
        self.press_sq = None
        self.dragging = False
        self._deselect_on_release = False

    def cancel_all(self) -> None:
        self.clear_selection()
        self.promotion = None
        self.hint = None

    def _compute_targets(self, sq: int) -> dict[int, list[chess.Move]]:
        targets: dict[int, list[chess.Move]] = {}
        for m in self.game.legal_moves_from(sq):
            targets.setdefault(m.to_square, []).append(m)
        return targets

    def _attempt(self, from_sq: int, to_sq: int) -> None:
        moves = self.targets.get(to_sq, [])
        if not moves:
            return
        if any(m.promotion for m in moves):
            self.promotion = {"from": from_sq, "to": to_sq, "color": self.game.turn, "t": 0.0, "hover": None}
            self._end_drag()
            return
        move = moves[0]
        self.clear_selection()
        self.on_move(move)

    # --------------------------------------------------------------- events
    def handle_event(self, event) -> bool:
        if self.promotion is not None:
            return self._promotion_event(event)
        if not self.interactive:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                return self._on_press(event.pos)
            if event.button == 3:
                self.clear_selection()
                return True
        elif event.type == pygame.MOUSEMOTION:
            self._on_motion(event)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            return self._on_release(event.pos)
        return False

    def _on_press(self, pos) -> bool:
        sq = self.pos_to_square(pos)
        if sq is None:
            return False
        if self.selected is not None and sq in self.targets:
            self._attempt(self.selected, sq)
            return True
        piece = self.game.board.piece_at(sq)
        if piece is not None and piece.color == self.game.turn and not self.game.is_over:
            self._deselect_on_release = sq == self.selected
            self.selected = sq
            self.targets = self._compute_targets(sq)
            self.press_sq, self.press_pos, self.dragging = sq, pos, False
            self.drag_pos = pos
        else:
            self.clear_selection()
        return True

    def _on_motion(self, event) -> None:
        self.hover_sq = self.pos_to_square(event.pos)
        if self.press_sq is None:
            return
        if not self.dragging:
            dx, dy = event.pos[0] - self.press_pos[0], event.pos[1] - self.press_pos[1]
            if event.buttons[0] and math.hypot(dx, dy) > DRAG_THRESHOLD:
                self.dragging = True
                self._deselect_on_release = False
        if self.dragging:
            self.drag_pos = event.pos

    def _on_release(self, pos) -> bool:
        if self.press_sq is None:
            return False
        src, was_drag, deselect = self.press_sq, self.dragging, self._deselect_on_release
        self._end_drag()
        if was_drag:
            dst = self.pos_to_square(pos)
            if dst is not None and dst != src and dst in self.targets:
                self._attempt(src, dst)
            elif dst is not None and dst != src and self.on_illegal:
                self.on_illegal()
        elif deselect:
            self.clear_selection()
        return True

    # ------------------------------------------------------------ promotion
    def _promotion_layout(self):
        cell = int(self.sq * 1.05)
        gap = max(8, self.sq // 8)
        pad = max(14, self.sq // 4)
        title_h = 34
        w = 4 * cell + 3 * gap + 2 * pad
        h = cell + 2 * pad + title_h
        panel = pygame.Rect(0, 0, w, h)
        panel.center = self.rect.center
        cells = []
        for i, pt in enumerate(PROMOTION_CHOICES):
            cells.append((pt, pygame.Rect(panel.x + pad + i * (cell + gap), panel.y + pad + title_h, cell, cell)))
        return panel, cells

    def _promotion_event(self, event) -> bool:
        promo = self.promotion
        panel, cells = self._promotion_layout()
        if event.type == pygame.MOUSEMOTION:
            promo["hover"] = next((pt for pt, r in cells if r.collidepoint(event.pos)), None)
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.promotion = None
            self.clear_selection()
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and promo["t"] > 0.12:
            for pt, r in cells:
                if r.collidepoint(event.pos):
                    move = chess.Move(promo["from"], promo["to"], promotion=pt)
                    self.promotion = None
                    self.clear_selection()
                    self.on_move(move)
                    return True
            if not panel.collidepoint(event.pos):
                self.promotion = None
                self.clear_selection()
            return True
        return event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)

    # --------------------------------------------------------------- update
    @property
    def animating(self) -> bool:
        return self.animator.busy()

    def play(self, anims) -> None:
        """Mulai animasi baru. Animasi sebelumnya langsung diselesaikan agar tidak saling tumpang tindih."""
        self.animator.clear()
        self.animator.add(*anims)
        self.hidden_squares = self.animator.hidden()

    def update(self, dt: float, mouse_pos) -> None:
        self.t += dt
        self.animator.update(dt)
        self.hidden_squares = self.animator.hidden()
        if self.promotion is not None:
            self.promotion["t"] = min(1.0, self.promotion["t"] + dt / 0.28)
        # kursor tangan saat di atas bidak yang bisa digerakkan
        want_hand = False
        if self.interactive and self.promotion is None and not self.game.is_over:
            sq = self.pos_to_square(mouse_pos)
            if sq is not None:
                piece = self.game.board.piece_at(sq)
                want_hand = (piece is not None and piece.color == self.game.turn) or sq in self.targets
        if want_hand != self._cursor_hand:
            self._cursor_hand = want_hand
            try:
                pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_HAND if want_hand else pygame.SYSTEM_CURSOR_ARROW)
            except pygame.error:
                pass

    # ----------------------------------------------------------------- draw
    def _board_surface(self) -> pygame.Surface:
        key = ("board", self.sq, self.flipped, id(self.theme))
        if key in self._surf_cache:
            return self._surf_cache[key]
        sq = self.sq
        size = sq * 8
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        font = get_font(max(11, int(sq * 0.2)), True)
        for row in range(8):
            for col in range(8):
                light = (row + col) % 2 == 0
                color = self.theme["light"] if light else self.theme["dark"]
                r = pygame.Rect(col * sq, row * sq, sq, sq)
                pygame.draw.rect(surf, color, r)
                label_color = self.theme["dark"] if light else self.theme["light"]
                if col == 0:  # nomor rank di kiri-atas kotak
                    rank = row + 1 if self.flipped else 8 - row
                    surf.blit(font.render(str(rank), True, label_color), (r.x + 4, r.y + 3))
                if row == 7:  # huruf file di kanan-bawah kotak
                    file_idx = 7 - col if self.flipped else col
                    img = font.render(chr(97 + file_idx), True, label_color)
                    surf.blit(img, (r.right - img.get_width() - 4, r.bottom - img.get_height() - 2))
        mask = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=12)
        surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        self._surf_cache[key] = surf
        return surf

    def _tint(self, color, alpha) -> pygame.Surface:
        key = ("tint", self.sq, color, alpha)
        if key not in self._surf_cache:
            s = pygame.Surface((self.sq, self.sq), pygame.SRCALPHA)
            s.fill((*color, alpha))
            self._surf_cache[key] = s
        return self._surf_cache[key]

    def _marker(self, kind: str) -> pygame.Surface:
        key = ("marker", self.sq, kind)
        if key not in self._surf_cache:
            sq = self.sq
            s = pygame.Surface((sq, sq), pygame.SRCALPHA)
            if kind == "dot":
                pygame.draw.circle(s, (20, 26, 36, 70), (sq // 2, sq // 2), int(sq * 0.16))
            else:
                pygame.draw.circle(s, (20, 26, 36, 80), (sq // 2, sq // 2), int(sq * 0.47), width=max(3, int(sq * 0.09)))
            self._surf_cache[key] = s
        return self._surf_cache[key]

    def draw(self, surface: pygame.Surface) -> None:
        board = self.game.board
        surface.blit(self._board_surface(), self.rect.topleft)

        last = self.game.last_move()
        if last is not None:
            for s in (last.from_square, last.to_square):
                surface.blit(self._tint(Colors.ACCENT, 85), self.square_rect(s))
        if self.selected is not None:
            surface.blit(self._tint(Colors.ACCENT, 140), self.square_rect(self.selected))

        # glow raja yang terkena check (berdenyut)
        if self.game.status.in_check:
            ksq = board.king(board.turn)
            if ksq is not None:
                r = self.square_rect(ksq)
                pulse = 0.6 + 0.4 * math.sin(self.t * 5.0)
                surface.blit(self._tint(Colors.DANGER, int(110 * pulse)), r)
                glow = make_glow(int(self.sq * 1.7), Colors.DANGER, 255)
                glow.set_alpha(int(255 * pulse))
                surface.blit(glow, glow.get_rect(center=r.center))

        # penanda langkah legal
        for to_sq, moves in self.targets.items():
            kind = "ring" if self.game.is_capture(moves[0]) else "dot"
            surface.blit(self._marker(kind), self.square_rect(to_sq))
        if self.dragging and self.hover_sq in self.targets:
            surface.blit(self._tint((255, 255, 255), 70), self.square_rect(self.hover_sq))

        # bidak
        psize = int(self.sq * PIECE_SCALE)
        for sq_i, piece in board.piece_map().items():
            if sq_i in self.hidden_squares:
                continue
            sprite = self.pieces.get(piece, psize)
            r = self.square_rect(sq_i)
            if self.dragging and sq_i == self.press_sq:
                ghost = sprite.copy()
                ghost.set_alpha(70)
                surface.blit(ghost, ghost.get_rect(center=r.center))
            else:
                surface.blit(sprite, sprite.get_rect(center=r.center))

        if self.hint is not None:
            self._draw_hint(surface)
        self.animator.draw_pieces(surface, self)
        self.animator.draw_fx(surface, self)

        if (self.show_san and self.selected is not None and self.hover_sq in self.targets
                and self.promotion is None):
            self._draw_san_tooltip(surface)

        if self.dragging and self.press_sq is not None:
            piece = board.piece_at(self.press_sq)
            if piece:
                big = self.pieces.get(piece, int(self.sq * 1.1))
                shadow = pygame.Surface((int(self.sq * 0.8), int(self.sq * 0.2)), pygame.SRCALPHA)
                pygame.draw.ellipse(shadow, (0, 0, 0, 80), shadow.get_rect())
                surface.blit(shadow, shadow.get_rect(center=(self.drag_pos[0], self.drag_pos[1] + self.sq * 0.42)))
                surface.blit(big, big.get_rect(center=(self.drag_pos[0], self.drag_pos[1] - 4)))

        if self.promotion is not None:
            self._draw_promotion(surface)

    def san_for_target(self, to_sq: int) -> str | None:
        """Notasi SAN langkah dari kotak terpilih ke `to_sq` (promosi memakai Queen)."""
        moves = self.targets.get(to_sq)
        if not moves:
            return None
        move = next((m for m in moves if m.promotion == chess.QUEEN), moves[0])
        return self.game.board.san(move)

    def _draw_san_tooltip(self, surface: pygame.Surface) -> None:
        san = self.san_for_target(self.hover_sq)
        if not san:
            return
        font = get_font(max(14, int(self.sq * 0.26)), True)
        img = font.render(san, True, Colors.TEXT_PRIMARY)
        r = self.square_rect(self.hover_sq)
        box = pygame.Rect(0, 0, img.get_width() + 20, img.get_height() + 12)
        box.midbottom = (r.centerx, r.y - 4)
        if box.y < self.rect.y + 2:
            box.midtop = (r.centerx, r.bottom + 4)
        box.clamp_ip(self.rect.inflate(-6, -6))
        draw_glass_panel(surface, box, radius=10, fill=(14, 18, 28), fill_alpha=240, border=Colors.ACCENT, border_alpha=230)
        surface.blit(img, img.get_rect(center=box.center))

    def _draw_hint(self, surface: pygame.Surface) -> None:
        """Panah saran langkah + sorotan kotak asal/tujuan."""
        f, t = self.hint
        ra, rb = self.square_rect(f), self.square_rect(t)
        for r in (ra, rb):
            surface.blit(self._tint(Colors.SUCCESS, 90), r)
        layer = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        off = self.rect.topleft
        a = pygame.Vector2(ra.centerx - off[0], ra.centery - off[1])
        b = pygame.Vector2(rb.centerx - off[0], rb.centery - off[1])
        d = b - a
        if d.length() < 1:
            return
        u = d.normalize()
        width = max(6, int(self.sq * 0.17))
        head = self.sq * 0.40
        end = b - u * head * 0.85
        start = a + u * self.sq * 0.18
        color = (*Colors.SUCCESS, 205)
        pygame.draw.line(layer, color, start, end, width)
        perp = pygame.Vector2(-u.y, u.x)
        tip = b - u * self.sq * 0.12
        pygame.draw.polygon(layer, color, [tip, tip - u * head + perp * head * 0.55, tip - u * head - perp * head * 0.55])
        surface.blit(layer, self.rect.topleft)

    def _draw_promotion(self, surface: pygame.Surface) -> None:
        promo = self.promotion
        t = promo["t"]
        dim = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        pygame.draw.rect(dim, (8, 10, 16, int(170 * ease_out_cubic(t))), dim.get_rect(), border_radius=12)
        surface.blit(dim, self.rect.topleft)

        panel, cells = self._promotion_layout()
        layer = pygame.Surface(panel.size, pygame.SRCALPHA)
        local = layer.get_rect()
        draw_glass_panel(layer, local, radius=20, fill=Colors.SECONDARY_BG, fill_alpha=245,
                         border=Colors.ACCENT, border_alpha=200, border_width=2)
        draw_text(layer, "Promote pawn to", get_font(17, True), Colors.TEXT_PRIMARY, (local.centerx, 22), anchor="center")
        for pt, r in cells:
            lr = r.move(-panel.x, -panel.y)
            hov = promo["hover"] == pt
            pygame.draw.rect(layer, lerp_color((36, 44, 62), Colors.ACCENT, 0.35 if hov else 0.0), lr, border_radius=14)
            pygame.draw.rect(layer, Colors.ACCENT if hov else (70, 80, 104), lr, width=2 if hov else 1, border_radius=14)
            sprite = self.pieces.get(chess.Piece(pt, promo["color"]), int(r.w * 0.92))
            layer.blit(sprite, sprite.get_rect(center=lr.center))
        s = ease_out_back(t / 0.85)
        if abs(s - 1.0) > 0.005:
            layer = pygame.transform.smoothscale(layer, (max(2, int(panel.w * s)), max(2, int(panel.h * s))))
        layer.set_alpha(int(255 * clamp(t * 4)))
        surface.blit(layer, layer.get_rect(center=panel.center))
