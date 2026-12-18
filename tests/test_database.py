"""Tes lapisan database: skema, CRUD, filter, PGN, rekonstruksi, dan pemulihan DB rusak."""
import io
import sqlite3
import time

import chess
import chess.pgn
import pytest

from core.chess_game import ChessGame
from database.db import SCHEMA_VERSION, Database
from database.game_repository import GameRepository, pgn_headers


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "t.db")
    yield GameRepository(db)
    db.close()


def play(game, *sans):
    for s in sans:
        game.push(game.board.parse_san(s))


def new(repo, mode="local", white="Budi", black="Ani", **kw):
    g = ChessGame(kw.pop("fen", None))
    return repo.create(mode, white, black, g.start_fen, **kw), g


def test_schema_created_with_version_and_columns(tmp_path):
    db = Database(tmp_path / "x.db")
    assert db.version == SCHEMA_VERSION == 1
    cols = {r["name"] for r in db.query("PRAGMA table_info(games)")}
    for needed in ("id", "mode", "player_name", "ai_difficulty", "result", "start_time", "end_time", "moves_uci",
                   "moves_san", "pgn", "final_fen"):
        assert needed in cols                                         # semua kolom yang diminta spesifikasi
    db.close()
    Database(tmp_path / "x.db").close()                               # membuka ulang tidak error / tidak dobel migrasi


def test_create_and_get_roundtrip_unicode(repo):
    gid, g = new(repo, "ai", "Anaïs ♞", "Stockfish 16", player_name="Anaïs ♞", human_color="white", ai_difficulty="beginner")
    rec = repo.get(gid)
    assert rec.id == gid and rec.mode == "ai" and rec.white_name == "Anaïs ♞" and rec.human_color == "white"
    assert rec.ai_difficulty == "beginner" and rec.result == "*" and rec.termination == "in_progress"
    assert not rec.finished and rec.move_count == 0 and rec.moves_uci == [] and rec.start_time
    assert repo.get(9999) is None


def test_save_state_stores_moves_pgn_fen_and_clock(repo):
    gid, g = new(repo)
    play(g, "e4", "e5", "Nf3")
    repo.save_state(gid, g, 12.5, 7.25)
    rec = repo.get(gid)
    assert rec.moves_uci == ["e2e4", "e7e5", "g1f3"] and rec.moves_san == ["e4", "e5", "Nf3"] and rec.move_count == 3
    assert rec.final_fen == g.board.fen() and (rec.white_secs, rec.black_secs) == (12.5, 7.25)
    parsed = chess.pgn.read_game(io.StringIO(rec.pgn))
    assert parsed.headers["White"] == "Budi" and parsed.headers["Black"] == "Ani"
    assert [m.uci() for m in parsed.mainline_moves()] == rec.moves_uci
    assert parsed.headers["Event"].startswith("ChessMaster AI") and parsed.headers["Date"].count(".") == 2


def test_finish_sets_result_termination_and_end_time_and_undo_reopens(repo):
    gid, g = new(repo)
    play(g, "f3", "e5", "g4", "Qh4#")
    repo.save_state(gid, g)
    rec = repo.get(gid)
    assert rec.finished and rec.result == "0-1" and rec.termination == "checkmate" and rec.end_time
    first_end = rec.end_time
    repo.save_state(gid, g)
    assert repo.get(gid).end_time == first_end                        # end_time stabil bila tersimpan ulang
    g.undo(1)
    repo.save_state(gid, g)
    rec = repo.get(gid)
    assert not rec.finished and rec.result == "*" and rec.end_time is None and rec.move_count == 3


def test_resignation_and_draw_terminations(repo):
    gid, g = new(repo)
    play(g, "e4")
    g.resign(chess.BLACK)
    repo.save_state(gid, g)
    rec = repo.get(gid)
    assert rec.result == "1-0" and rec.termination == "resignation"
    gid2, g2 = new(repo, fen="7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    repo.save_state(gid2, g2)
    assert repo.get(gid2).termination == "stalemate" and repo.get(gid2).result == "1/2-1/2"


def test_custom_start_fen_roundtrip_through_pgn_and_to_game(repo):
    fen = "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 7"
    gid, g = new(repo, "practice", "White", "Black", fen=fen)
    play(g, "Ra5", "Rb1")
    repo.save_state(gid, g)
    rec = repo.get(gid)
    again = GameRepository.to_game(rec)
    assert again.board.fen() == g.board.fen() and again.san_list() == ["Ra5", "Rb1"] and rec.start_fen == fen
    parsed = chess.pgn.read_game(io.StringIO(rec.pgn))
    assert parsed.headers["FEN"] == fen and parsed.end().board().fen() == g.board.fen()


def test_to_game_rejects_corrupt_moves(repo):
    gid, g = new(repo)
    play(g, "e4")
    repo.save_state(gid, g)
    rec = repo.get(gid)
    rec.moves_uci = ["e2e4", "e2e4"]                                   # langkah kedua ilegal
    with pytest.raises(ValueError, match="rusak"):
        GameRepository.to_game(rec)
    rec.moves_uci = ["zzzz"]
    with pytest.raises(ValueError):
        GameRepository.to_game(rec)


def test_list_filters_search_order_paging_and_count(repo):
    ids = []
    for i, (mode, w, b) in enumerate([("ai", "Budi", "Stockfish"), ("local", "Citra", "Dewi"),
                                      ("practice", "White", "Black"), ("ai", "Eka", "Stockfish")]):
        gid, g = new(repo, mode, w, b, human_color="white" if mode == "ai" else None)
        play(g, "e4")
        repo.save_state(gid, g)
        repo.db.execute("UPDATE games SET start_time=? WHERE id=?", (f"2026-12-0{i + 1}T10:00:00+00:00", gid))
        ids.append(gid)
    assert [r.id for r in repo.list()] == ids[::-1]                    # terbaru dulu
    assert [r.id for r in repo.list(mode="ai")] == [ids[3], ids[0]] and repo.count("ai") == 2 and repo.count() == 4
    assert [r.id for r in repo.list(search="citra")] == [ids[1]]       # pencarian nama (tak peka huruf besar)
    assert repo.count(search="stockfish") == 2 and repo.count("local", "stockfish") == 0
    assert [r.id for r in repo.list(limit=2, offset=1)] == [ids[2], ids[1]]


def test_delete_and_delete_all(repo):
    a, _ = new(repo)
    b, _ = new(repo)
    repo.delete(a)
    assert repo.get(a) is None and repo.get(b) is not None
    repo.delete_all()
    assert repo.count() == 0


def test_outcome_for_human_and_stats(repo):
    def make(color, sans, resign=None):
        gid, g = new(repo, "ai", "H" if color == "white" else "Stockfish", "Stockfish" if color == "white" else "H",
                     human_color=color)
        play(g, *sans)
        if resign is not None:
            g.resign(resign)
        repo.save_state(gid, g)
        return repo.get(gid)
    assert make("white", ["f3", "e5", "g4", "Qh4#"]).outcome_for_human() == "loss"       # putih (manusia) dimatikan
    assert make("black", ["f3", "e5", "g4", "Qh4#"]).outcome_for_human() == "win"
    assert make("white", ["e4"], resign=chess.BLACK).outcome_for_human() == "win"
    unfinished = make("white", ["e4"])
    assert unfinished.outcome_for_human() is None and not unfinished.finished
    gid, g = new(repo, "local")
    play(g, "f3", "e5", "g4", "Qh4#")
    repo.save_state(gid, g)
    assert repo.get(gid).outcome_for_human() is None                  # bukan mode AI
    assert repo.ai_stats() == {"win": 2, "loss": 1, "draw": 0}


def test_persists_across_reopen(tmp_path):
    path = tmp_path / "p.db"
    db = Database(path)
    r = GameRepository(db)
    gid, g = new(r)
    play(g, "d4", "d5")
    r.save_state(gid, g)
    db.close()
    again = GameRepository(Database(path))
    assert again.get(gid).moves_san == ["d4", "d5"]


def test_corrupt_database_is_quarantined_and_recreated(tmp_path):
    path = tmp_path / "bad.db"
    path.write_bytes(b"ini bukan database sqlite " * 50)
    db = Database(path)
    assert db.version == 1 and GameRepository(db).count() == 0
    assert any(p.name.startswith("bad.db.corrupt-") for p in tmp_path.iterdir())     # file lama diamankan


def test_save_state_unknown_id_raises(repo):
    with pytest.raises(KeyError):
        repo.save_state(123, ChessGame())


def test_pgn_headers_include_difficulty():
    h = pgn_headers("ai", "2026-12-16T03:00:00+00:00", "Beginner (~600)")
    assert h["AIDifficulty"] == "Beginner (~600)" and h["Event"] == "ChessMaster AI - vs AI"
