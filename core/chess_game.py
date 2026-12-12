"""ChessGame: pembungkus python-chess dengan riwayat langkah, undo/redo, resign, dan ekspor PGN."""
from __future__ import annotations

from dataclasses import dataclass

import chess
import chess.pgn

from core.chess_rules import GameStatus, compute_status, material


@dataclass
class MoveRecord:
    move: chess.Move
    san: str
    mover: bool
    captured: chess.Piece | None = None
    clock: tuple[float, float] | None = None  # (detik putih, detik hitam) setelah langkah ini
    # --- info untuk animasi (diisi saat langkah direkam, sebelum board.push) ---
    moved: chess.Piece | None = None            # bidak yang berpindah (pion bila promosi)
    captured_sq: int | None = None              # kotak bidak yang dimakan (beda dengan tujuan pada en passant)
    rook_move: tuple[int, int] | None = None    # (dari, ke) benteng saat rokade
    promotion: chess.Piece | None = None        # bidak hasil promosi
    gives_check: bool = False


class ChessGame:
    def __init__(self, fen: str | None = None):
        self.reset(fen)

    # ------------------------------------------------------------- lifecycle
    def reset(self, fen: str | None = None) -> None:
        self.board = chess.Board(fen) if fen else chess.Board()
        self.start_fen = self.board.fen()
        self.history: list[MoveRecord] = []
        self.redo_stack: list[MoveRecord] = []
        self.resigned: bool | None = None
        self.status: GameStatus = compute_status(self.board)

    # --------------------------------------------------------------- queries
    @property
    def turn(self) -> bool:
        return self.board.turn

    @property
    def is_over(self) -> bool:
        return self.status.over

    def last_move(self) -> chess.Move | None:
        return self.history[-1].move if self.history else None

    def legal_moves_from(self, square: int) -> list[chess.Move]:
        if self.is_over:
            return []
        return [m for m in self.board.legal_moves if m.from_square == square]

    def is_promotion(self, from_sq: int, to_sq: int) -> bool:
        return any(m.promotion for m in self.legal_moves_from(from_sq) if m.to_square == to_sq)

    def is_capture(self, move: chess.Move) -> bool:
        return self.board.is_capture(move)

    # ----------------------------------------------------------------- moves
    def push(self, move: chess.Move) -> MoveRecord:
        if self.is_over:
            raise ValueError("Permainan sudah selesai")
        if move not in self.board.legal_moves:
            raise ValueError(f"Langkah ilegal: {move.uci()}")
        rec = self._record(move)
        self.board.push(move)
        self.history.append(rec)
        self.redo_stack.clear()
        self.status = compute_status(self.board, self.resigned)
        return rec

    def push_uci(self, uci: str) -> MoveRecord:
        return self.push(chess.Move.from_uci(uci))

    def _record(self, move: chess.Move) -> MoveRecord:
        b = self.board
        mover = b.turn
        moved = b.piece_at(move.from_square)
        captured_sq = None
        if b.is_en_passant(move):
            captured = chess.Piece(chess.PAWN, not mover)
            captured_sq = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
        else:
            captured = b.piece_at(move.to_square)
            if captured:
                captured_sq = move.to_square
        rook_move = None
        if b.is_castling(move):
            rank = chess.square_rank(move.from_square)
            kingside = chess.square_file(move.to_square) > chess.square_file(move.from_square)
            rook_move = (chess.square(7 if kingside else 0, rank), chess.square(5 if kingside else 3, rank))
        promotion = chess.Piece(move.promotion, mover) if move.promotion else None
        return MoveRecord(move, b.san(move), mover, captured, None, moved, captured_sq, rook_move, promotion,
                          b.gives_check(move))

    # ------------------------------------------------------------ undo / redo
    def can_undo(self, plies: int = 1) -> bool:
        return len(self.history) >= plies > 0

    def can_redo(self, plies: int = 1) -> bool:
        return len(self.redo_stack) >= plies > 0

    def undo(self, plies: int = 1) -> list[MoveRecord]:
        undone = []
        for _ in range(plies):
            if not self.history:
                break
            self.board.pop()
            rec = self.history.pop()
            self.redo_stack.append(rec)
            undone.append(rec)
        self.resigned = None
        self.status = compute_status(self.board)
        return undone

    def redo(self, plies: int = 1) -> list[MoveRecord]:
        redone = []
        for _ in range(plies):
            if not self.redo_stack:
                break
            rec = self.redo_stack.pop()
            self.board.push(rec.move)
            self.history.append(rec)
            redone.append(rec)
        self.status = compute_status(self.board, self.resigned)
        return redone

    # ---------------------------------------------------------------- resign
    def resign(self, color: bool) -> None:
        if self.is_over:
            return
        self.resigned = color
        self.status = compute_status(self.board, self.resigned)

    # ------------------------------------------------------------ information
    def captured_by(self, color: bool) -> list[chess.Piece]:
        """Bidak lawan yang dimakan oleh `color`, diurutkan dari nilai tertinggi."""
        from core.chess_rules import PIECE_VALUES
        pieces = [r.captured for r in self.history if r.mover == color and r.captured]
        return sorted(pieces, key=lambda p: (-PIECE_VALUES[p.piece_type], p.piece_type))

    def material_diff(self) -> int:
        """Positif bila putih unggul material."""
        w, b = material(self.board)
        return w - b

    def san_list(self) -> list[str]:
        return [r.san for r in self.history]

    def to_pgn(self, white: str = "White", black: str = "Black", extra_headers: dict | None = None) -> str:
        game = chess.pgn.Game()
        start = chess.Board(self.start_fen)
        game.setup(start)
        game.headers["White"] = white
        game.headers["Black"] = black
        game.headers["Result"] = self.status.result
        for k, v in (extra_headers or {}).items():
            game.headers[k] = v
        node = game
        for rec in self.history:
            node = node.add_variation(rec.move)
        return str(game)
