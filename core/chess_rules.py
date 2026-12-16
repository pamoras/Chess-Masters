"""Penentuan status permainan. Semua aturan catur dihitung oleh python-chess (tanpa implementasi manual)."""
from __future__ import annotations

import math
from dataclasses import dataclass

import chess

PIECE_VALUES = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0,
}
PROMOTION_CHOICES = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]

_DRAW_DETAIL = {
    "stalemate": "Draw by stalemate",
    "insufficient_material": "Draw by insufficient material",
    "threefold_repetition": "Draw by threefold repetition",
    "fifty_move_rule": "Draw by the fifty-move rule",
}


def color_name(color: bool) -> str:
    return "White" if color == chess.WHITE else "Black"


@dataclass(frozen=True)
class GameStatus:
    over: bool = False
    result: str = "*"            # "1-0", "0-1", "1/2-1/2", "*"
    winner: bool | None = None   # chess.WHITE / chess.BLACK / None
    reason: str = ""
    in_check: bool = False
    turn: bool = chess.WHITE

    @property
    def headline(self) -> str:
        if not self.over:
            return "Check!" if self.in_check else f"{color_name(self.turn)} to move"
        return {"checkmate": "Checkmate", "resignation": "Resignation", "stalemate": "Stalemate"}.get(
            self.reason, "Draw")

    @property
    def detail(self) -> str:
        if not self.over:
            return f"{color_name(self.turn)} to move" if self.in_check else ""
        if self.reason == "checkmate":
            return f"{color_name(self.winner)} wins by checkmate"
        if self.reason == "resignation":
            return f"{color_name(not self.winner)} resigned. {color_name(self.winner)} wins"
        return _DRAW_DETAIL.get(self.reason, "Draw")


def compute_status(board: chess.Board, resigned: bool | None = None) -> GameStatus:
    check = board.is_check()
    turn = board.turn
    if resigned is not None:
        return GameStatus(True, "0-1" if resigned == chess.WHITE else "1-0", not resigned, "resignation", check, turn)
    if board.is_checkmate():
        winner = not turn
        return GameStatus(True, "1-0" if winner == chess.WHITE else "0-1", winner, "checkmate", True, turn)
    if board.is_stalemate():
        return GameStatus(True, "1/2-1/2", None, "stalemate", False, turn)
    if board.is_insufficient_material():
        return GameStatus(True, "1/2-1/2", None, "insufficient_material", check, turn)
    if board.is_repetition(3):
        return GameStatus(True, "1/2-1/2", None, "threefold_repetition", check, turn)
    if board.is_fifty_moves():
        return GameStatus(True, "1/2-1/2", None, "fifty_move_rule", check, turn)
    return GameStatus(False, "*", None, "", check, turn)


def material(board: chess.Board) -> tuple[int, int]:
    """(nilai material putih, nilai material hitam) dalam satuan pion."""
    totals = {chess.WHITE: 0, chess.BLACK: 0}
    for piece in board.piece_map().values():
        totals[piece.color] += PIECE_VALUES[piece.piece_type]
    return totals[chess.WHITE], totals[chess.BLACK]


def eval_fraction(board: chess.Board, status: GameStatus) -> float:
    """Porsi bar evaluasi untuk putih (0..1) berdasarkan material. Diganti evaluasi Stockfish di Tahap 5."""
    if status.over:
        return 0.5 if status.winner is None else (1.0 if status.winner == chess.WHITE else 0.0)
    w, b = material(board)
    return 1.0 / (1.0 + math.exp(-(w - b) / 3.0))


def validate_fen(text: str) -> tuple[bool, str, str | None]:
    """Validasi FEN dari pengguna. Mengembalikan (ok, pesan, fen_ternormalisasi).
    Teks kosong = posisi awal standar. FEN yang hanya berisi penempatan bidak dilengkapi otomatis."""
    text = (text or "").strip()
    if not text:
        return True, "Posisi awal standar", None
    parts = text.split()
    if len(parts) == 1:
        text = f"{parts[0]} w - - 0 1"
    try:
        board = chess.Board(text)
    except ValueError:
        return False, "Format FEN tidak valid. Contoh: 8/8/8/4k3/8/8/4P3/4K3 w - - 0 1", None
    if not board.is_valid():
        flags = board.status()
        if flags & (chess.STATUS_NO_WHITE_KING | chess.STATUS_NO_BLACK_KING | chess.STATUS_TOO_MANY_KINGS):
            why = "setiap pihak harus punya tepat satu raja"
        elif flags & chess.STATUS_PAWNS_ON_BACKRANK:
            why = "pion tidak boleh berada di baris pertama/terakhir"
        elif flags & chess.STATUS_OPPOSITE_CHECK:
            why = "raja pihak yang tidak jalan sedang terkena skak"
        else:
            why = "jumlah bidak atau hak rokade tidak masuk akal"
        return False, f"Posisi tidak valid: {why}.", None
    if board.is_game_over():
        return True, "Posisi ini sudah berakhir (skakmat/seri), cocok untuk melihat tampilan hasil.", board.fen()
    moves = board.legal_moves.count()
    return True, f"{color_name(board.turn)} to move \u00b7 {moves} langkah legal", board.fen()
