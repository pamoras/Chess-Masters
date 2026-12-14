"""Tes aturan catur: memastikan ChessGame/compute_status memakai python-chess dengan benar."""
import chess
import pytest

from core.chess_game import ChessGame
from core.chess_rules import compute_status, eval_fraction, material


def play(game, *sans):
    for san in sans:
        game.push(game.board.parse_san(san))


def test_initial_position():
    g = ChessGame()
    assert len(list(g.board.legal_moves)) == 20
    assert g.turn == chess.WHITE and not g.is_over


def test_illegal_move_rejected():
    g = ChessGame()
    with pytest.raises(ValueError):
        g.push(chess.Move.from_uci("e2e5"))
    with pytest.raises(ValueError):
        g.push(chess.Move.from_uci("e7e5"))  # bukan giliran hitam


def test_fools_mate_is_checkmate():
    g = ChessGame()
    play(g, "f3", "e5", "g4", "Qh4#")
    assert g.status.over and g.status.reason == "checkmate"
    assert g.status.winner == chess.BLACK and g.status.result == "0-1"
    assert g.status.in_check
    with pytest.raises(ValueError):
        g.push(chess.Move.from_uci("a2a3"))  # tidak bisa melangkah setelah selesai


def test_stalemate():
    g = ChessGame("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert g.status.over and g.status.reason == "stalemate" and g.status.winner is None


def test_insufficient_material():
    assert ChessGame("8/8/4k3/8/8/3K4/8/8 w - - 0 1").status.reason == "insufficient_material"
    assert ChessGame("8/8/4k3/8/8/3K4/6B1/8 w - - 0 1").status.reason == "insufficient_material"
    assert not ChessGame("8/8/4k3/8/8/3K4/6R1/8 w - - 0 1").status.over


def test_castling_kingside_and_rights_lost():
    g = ChessGame()
    play(g, "e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O")
    assert g.board.piece_at(chess.G1) == chess.Piece(chess.KING, chess.WHITE)
    assert g.board.piece_at(chess.F1) == chess.Piece(chess.ROOK, chess.WHITE)
    assert not g.board.has_castling_rights(chess.WHITE)


def test_cannot_castle_through_check():
    g = ChessGame("4k3/8/8/8/8/5r2/8/4K2R w K - 0 1")  # f1 diserang benteng f3
    assert chess.Move.from_uci("e1g1") not in g.board.legal_moves


def test_en_passant_capture_recorded():
    g = ChessGame()
    play(g, "e4", "a6", "e5", "d5")
    ep = chess.Move.from_uci("e5d6")
    assert ep in g.board.legal_moves
    rec = g.push(ep)
    assert rec.captured == chess.Piece(chess.PAWN, chess.BLACK)
    assert g.board.piece_at(chess.D5) is None


def test_promotion_requires_choice():
    g = ChessGame("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    assert g.is_promotion(chess.A7, chess.A8)
    assert chess.Move.from_uci("a7a8") not in g.board.legal_moves  # tanpa pilihan = ilegal
    g.push(chess.Move.from_uci("a7a8n"))
    assert g.board.piece_at(chess.A8).piece_type == chess.KNIGHT


def test_threefold_repetition_draw():
    g = ChessGame()
    play(g, "Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8")
    assert g.status.over and g.status.reason == "threefold_repetition"


def test_fifty_move_rule_draw():
    g = ChessGame("8/8/4k3/8/8/3K4/6R1/8 w - - 99 80")
    assert not g.is_over
    g.push(chess.Move.from_uci("g2g3"))
    assert g.status.over and g.status.reason == "fifty_move_rule"


def test_checkmate_takes_precedence_over_fifty_move():
    status = compute_status(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 100 90"))
    assert status.reason == "stalemate"  # selain draw 50 langkah, stalemate lebih spesifik
    mate = compute_status(chess.Board("R5k1/5ppp/8/8/8/8/8/6K1 b - - 100 90"))
    assert mate.reason == "checkmate"


def test_resignation():
    g = ChessGame()
    play(g, "e4")
    g.resign(chess.BLACK)
    assert g.status.over and g.status.reason == "resignation"
    assert g.status.winner == chess.WHITE and g.status.result == "1-0"
    assert "Black resigned" in g.status.detail


def test_check_flag():
    g = ChessGame()
    play(g, "e4", "f6", "Qh5+")
    assert g.status.in_check and not g.status.over and g.status.headline == "Check!"


def test_material_and_eval_fraction():
    g = ChessGame()
    assert material(g.board) == (39, 39)
    assert eval_fraction(g.board, g.status) == pytest.approx(0.5)
    g2 = ChessGame("rnb1kbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")  # hitam tanpa ratu
    assert eval_fraction(g2.board, g2.status) > 0.9
