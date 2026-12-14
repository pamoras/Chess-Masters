"""Tes ChessGame: riwayat, undo/redo, bidak yang dimakan, PGN, format riwayat."""
import chess
import chess.pgn
import io

from core.chess_game import ChessGame
from core.game_state import GameClock
from core.move_history import format_rows, last_ply_position


def play(game, *sans):
    for san in sans:
        game.push(game.board.parse_san(san))


def test_san_history_and_rows():
    g = ChessGame()
    play(g, "e4", "e5", "Nf3")
    assert g.san_list() == ["e4", "e5", "Nf3"]
    assert format_rows(g) == [(1, "e4", "e5"), (2, "Nf3", None)]
    assert last_ply_position(g) == (1, 0)


def test_rows_when_black_starts():
    g = ChessGame("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
    play(g, "e5", "Nf3")
    assert format_rows(g) == [(1, None, "e5"), (2, "Nf3", None)]
    assert last_ply_position(g) == (1, 0)


def test_undo_redo_roundtrip():
    g = ChessGame()
    play(g, "e4", "e5", "Nf3")
    fen_after = g.board.fen()
    g.undo(2)
    assert g.san_list() == ["e4"] and g.turn == chess.BLACK
    assert g.can_redo(2)
    g.redo(2)
    assert g.board.fen() == fen_after and g.san_list() == ["e4", "e5", "Nf3"]


def test_new_move_clears_redo():
    g = ChessGame()
    play(g, "e4", "e5")
    g.undo()
    assert g.can_redo()
    play(g, "c5")
    assert not g.can_redo()


def test_undo_reopens_finished_game():
    g = ChessGame()
    play(g, "f3", "e5", "g4", "Qh4#")
    assert g.is_over
    g.undo()
    assert not g.is_over and g.turn == chess.BLACK
    g.redo()
    assert g.status.reason == "checkmate"


def test_undo_after_resign_clears_resignation():
    g = ChessGame()
    play(g, "e4")
    g.resign(chess.BLACK)
    g.undo()
    assert not g.is_over and g.resigned is None


def test_undo_with_nothing_is_safe():
    g = ChessGame()
    assert not g.can_undo() and g.undo() == []
    assert not g.can_redo() and g.redo() == []


def test_captured_pieces_including_en_passant_and_promotion():
    g = ChessGame()
    play(g, "e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5")
    assert [p.symbol() for p in g.captured_by(chess.WHITE)] == ["p"]
    assert [p.symbol() for p in g.captured_by(chess.BLACK)] == ["P"]
    g2 = ChessGame()
    play(g2, "e4", "a6", "e5", "d5", "exd6")
    assert [p.symbol() for p in g2.captured_by(chess.WHITE)] == ["p"]


def test_material_diff_after_capture():
    g = ChessGame()
    play(g, "e4", "d5", "exd5")
    assert g.material_diff() == 1


def test_pgn_export_roundtrip():
    g = ChessGame()
    play(g, "e4", "e5", "Nf3", "Nc6", "Bb5")
    pgn = g.to_pgn("Budi", "Ani")
    parsed = chess.pgn.read_game(io.StringIO(pgn))
    assert parsed.headers["White"] == "Budi" and parsed.headers["Black"] == "Ani"
    assert [m.uci() for m in parsed.mainline_moves()] == [r.move.uci() for r in g.history]
    assert parsed.end().board().fen() == g.board.fen()


def test_clock_snapshot_restore_and_format():
    c = GameClock()
    c.tick(65, chess.WHITE)
    c.tick(3, chess.BLACK)
    snap = c.snapshot()
    c.tick(10, chess.WHITE)
    c.restore(snap)
    assert c.snapshot() == (65, 3)
    assert GameClock.fmt(65) == "01:05" and GameClock.fmt(3725) == "1:02:05"


def test_reset_keeps_same_object():
    g = ChessGame()
    board_before = g.board
    play(g, "e4")
    g.reset()
    assert g.history == [] and g.board is not board_before and g.turn == chess.WHITE
