"""Gambar papan kecil statis dari sebuah FEN (pratinjau di Game History)."""
from __future__ import annotations

import chess
import pygame

from core.constants import BOARD_THEMES


def render_position(fen: str, size: int, pieces, board_theme: str = "classic", flipped: bool = False) -> pygame.Surface:
    sq = max(4, size // 8)
    theme = BOARD_THEMES.get(board_theme, BOARD_THEMES["classic"])
    surf = pygame.Surface((sq * 8, sq * 8), pygame.SRCALPHA)
    for row in range(8):
        for col in range(8):
            color = theme["light"] if (row + col) % 2 == 0 else theme["dark"]
            pygame.draw.rect(surf, color, (col * sq, row * sq, sq, sq))
    try:
        board = chess.Board(fen)
    except ValueError:
        board = chess.Board(None)
    for square, piece in board.piece_map().items():
        f, r = chess.square_file(square), chess.square_rank(square)
        col, row = (7 - f, r) if flipped else (f, 7 - r)
        sprite = pieces.get(piece, int(sq * 0.95))
        surf.blit(sprite, sprite.get_rect(center=(col * sq + sq // 2, row * sq + sq // 2)))
    mask = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=max(6, sq // 3))
    surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return surf
