"""Format riwayat langkah (SAN) menjadi baris bernomor untuk panel informasi."""
from __future__ import annotations

import chess

from core.chess_game import ChessGame


def rows_from_sans(start_fen: str, sans: list[str]) -> list[tuple[int, str | None, str | None]]:
    """[(nomor, san_putih, san_hitam), ...] dari daftar SAN. Mendukung posisi awal dengan giliran hitam."""
    start = chess.Board(start_fen)
    rows: list[tuple[int, str | None, str | None]] = []
    number = start.fullmove_number
    i = 0
    if sans and start.turn == chess.BLACK:
        rows.append((number, None, sans[0]))
        i, number = 1, number + 1
    while i < len(sans):
        rows.append((number, sans[i], sans[i + 1] if i + 1 < len(sans) else None))
        i += 2
        number += 1
    return rows


def ply_cell(start_fen: str, ply_index: int) -> tuple[int, int]:
    """(indeks baris, kolom 0=putih/1=hitam) untuk langkah ke-`ply_index` (0 = langkah pertama)."""
    offset = 1 if chess.Board(start_fen).turn == chess.BLACK else 0
    return (ply_index + offset) // 2, (ply_index + offset) % 2


def format_rows(game: ChessGame) -> list[tuple[int, str | None, str | None]]:
    return rows_from_sans(game.start_fen, game.san_list())


def last_ply_position(game: ChessGame) -> tuple[int, int] | None:
    """(indeks baris, kolom 0=putih/1=hitam) untuk langkah terakhir, untuk sorotan di daftar."""
    if not game.history:
        return None
    start = chess.Board(game.start_fen)
    offset = 1 if start.turn == chess.BLACK else 0
    ply = len(game.history) - 1 + offset
    return ply // 2, ply % 2
