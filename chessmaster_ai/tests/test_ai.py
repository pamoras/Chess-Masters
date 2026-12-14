"""Tes lapisan AI: lokasi/validasi engine, AIController (engine palsu), dan Stockfish asli (di-skip bila tidak ada)."""
import os
import time

import chess
import pytest

from core.ai_controller import AIController, MIN_THINK
from core.ai_engine import (AIEngine, EngineResult, find_stockfish, resolve_engine_path, validate_engine)
from core.chess_game import ChessGame
from core.difficulty import DIFFICULTY_LEVELS, DIFFICULTY_ORDER
from tests.fakes import FakeEngine, first_legal

STOCKFISH = find_stockfish("")
needs_engine = pytest.mark.skipif(STOCKFISH is None, reason="Stockfish tidak terpasang")


# ------------------------------------------------------------------ hasil & label evaluasi
def test_result_fraction_and_labels():
    assert EngineResult("eval", 1, cp=0).white_fraction == pytest.approx(0.5)
    assert EngineResult("eval", 1, cp=300).white_fraction > 0.7 > EngineResult("eval", 1, cp=100).white_fraction
    assert EngineResult("eval", 1, cp=-300).white_fraction < 0.3
    assert EngineResult("eval", 1, mate=3).white_fraction == 1.0 and EngineResult("eval", 1, mate=-2).white_fraction == 0.0
    assert EngineResult("eval", 1, cp=134).label == "+1.3" and EngineResult("eval", 1, cp=-250).label == "-2.5"
    assert EngineResult("eval", 1, mate=-4).label == "M4" and EngineResult("eval", 1, cp=2).label == "0.0"
    assert EngineResult("eval", 1, cp=100000).white_fraction < 1.0001       # aman terhadap nilai ekstrem


# ------------------------------------------------------------------ lokasi & validasi engine
def test_resolve_engine_path_handles_quotes_missing_and_folders(tmp_path):
    assert resolve_engine_path("") is None and resolve_engine_path("   ") is None
    assert resolve_engine_path(str(tmp_path / "nope")) is None
    exe = tmp_path / ("stockfish.exe" if os.name == "nt" else "stockfish")
    exe.write_text("x")
    exe.chmod(0o755)
    assert resolve_engine_path(f'"{exe}"') == exe              # tanda kutip hasil copy-paste Windows
    assert resolve_engine_path(str(tmp_path)) == exe           # folder -> file engine di dalamnya
    (tmp_path / "readme.txt").write_text("x")
    other = tmp_path / "empty"
    other.mkdir()
    assert resolve_engine_path(str(other)) is None


def test_validate_engine_friendly_errors(tmp_path):
    assert "tidak ditemukan" in validate_engine(str(tmp_path / "x" / "stockfish.exe")).message
    bad = tmp_path / "stockfish"
    bad.write_text("#!/bin/sh\necho bukan-uci\n")
    bad.chmod(0o755)
    res = validate_engine(str(bad), timeout=3)
    assert not res.ok and "UCI" in res.message
    empty_dir = tmp_path / "d"
    empty_dir.mkdir()
    assert "Folder" in validate_engine(str(empty_dir)).message


@needs_engine
def test_validate_real_engine_and_folder():
    res = validate_engine(STOCKFISH)
    assert res.ok and "Stockfish" in res.name
    assert validate_engine(os.path.dirname(STOCKFISH)).ok


# --------------------------------------------------------------- AIController (engine palsu)
def make(hold=False, picker=first_legal):
    eng = FakeEngine(hold=hold, picker=picker)
    return eng, AIController(eng)


def test_controller_requests_move_with_difficulty_params_on_ai_turn():
    for key in DIFFICULTY_ORDER:
        eng, ai = make()
        g = ChessGame()
        ai.sync(g, chess.WHITE, key)
        lv = DIFFICULTY_LEVELS[key]
        req = eng.requests[-1]
        assert req["kind"] == "move" and req["skill"] == lv["skill_level"]
        assert req["depth"] == lv["depth"] and req["movetime"] == lv["movetime"]
        assert ai.thinking


def test_controller_requests_eval_on_human_turn_and_cancels_previous():
    eng, ai = make()
    g = ChessGame()
    ai.sync(g, chess.BLACK, "beginner")          # giliran putih (manusia) -> evaluasi saja
    assert eng.kinds() == ["eval"] and not ai.thinking
    ai.sync(g, chess.BLACK, "beginner")
    assert eng.cancels == 2                      # tiap sync membatalkan pekerjaan sebelumnya


def test_controller_holds_move_until_min_think_and_release_allowed():
    eng, ai = make()
    g = ChessGame()
    ai.sync(g, chess.WHITE, "beginner")
    assert ai.poll() == []                       # hasil tiba, tapi belum melewati jeda minimum
    ai.tick(MIN_THINK + 0.01)
    assert ai.poll(can_release=False) == []      # UI belum mengizinkan (mis. animasi)
    ev = ai.poll(can_release=True)
    assert ev and ev[0][0] == "ai_move" and ev[0][1] in g.board.legal_moves and not ai.thinking
    assert ai.eval is not None


def test_controller_discards_results_after_cancel():
    eng, ai = make(hold=True)
    g = ChessGame()
    ai.sync(g, chess.WHITE, "expert")
    g.push(chess.Move.from_uci("e2e4"))
    ai.sync(g, None, "expert")                   # posisi berubah: pekerjaan lama batal
    eng.release()
    ai.tick(5)
    assert [e for e in ai.poll() if e[0] == "ai_move"] == []
    assert ai.eval is None or ai.eval.kind == "eval"


def test_controller_no_work_when_game_over():
    eng, ai = make()
    g = ChessGame()
    for san in ["f3", "e5", "g4", "Qh4#"]:
        g.push(g.board.parse_san(san))
    ai.sync(g, chess.WHITE, "expert")
    assert eng.requests == [] and not ai.thinking


def test_controller_hint_flow_and_single_flight():
    eng, ai = make()
    g = ChessGame()
    ai.sync(g, None, "beginner")
    ai.request_hint(g)
    ai.request_hint(g)                           # permintaan kedua diabaikan selagi pending
    assert eng.kinds().count("hint") == 1 and ai.hint_pending
    events = ai.poll()
    assert [e[0] for e in events] == ["hint"] and not ai.hint_pending


def test_controller_reports_engine_error_once():
    eng, ai = make()
    eng.inject_error = "boom"
    g = ChessGame()
    ai.sync(g, chess.WHITE, "beginner")
    first = ai.poll()
    assert first == [("error", "boom")]
    assert ai.poll() == []


# --------------------------------------------------------------------- Stockfish asli
def wait_results(engine, n=1, timeout=10.0):
    out, end = [], time.time() + timeout
    while len(out) < n and time.time() < end:
        out += engine.poll()
        time.sleep(0.02)
    return out


@pytest.fixture(scope="module")
def real_engine():
    e = AIEngine(STOCKFISH)
    assert e.ready.wait(15) and e.error is None
    yield e
    e.shutdown()


@needs_engine
@pytest.mark.parametrize("key", DIFFICULTY_ORDER)
def test_real_engine_returns_legal_move_for_every_level(real_engine, key):
    lv = DIFFICULTY_LEVELS[key]
    board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    t0 = time.time()
    real_engine.request("move", board, skill=lv["skill_level"], depth=lv["depth"], movetime=lv["movetime"])
    res = wait_results(real_engine)[0]
    assert res.error is None and res.move in board.legal_moves
    assert time.time() - t0 < lv["movetime"] + 2.5      # batas waktu analisis dihormati


@needs_engine
def test_real_engine_eval_detects_mate_and_material(real_engine):
    real_engine.request("eval", chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"), depth=10, movetime=1)
    r = wait_results(real_engine)[0]
    assert r.mate == 1 and r.label == "M1" and r.white_fraction == 1.0
    real_engine.request("eval", chess.Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1"), depth=10, movetime=1)
    r = wait_results(real_engine)[0]
    assert r.cp is not None and r.cp > 500 and r.white_fraction > 0.8
    real_engine.request("eval", chess.Board("3qk3/8/8/8/8/8/8/4K3 w - - 0 1"), depth=10, movetime=1)
    r = wait_results(real_engine)[0]
    assert r.cp < -500 and r.white_fraction < 0.2         # sudut pandang putih, walau giliran hitam tidak


@needs_engine
def test_real_engine_cancel_discards_and_recovers(real_engine):
    board = chess.Board()
    real_engine.request("move", board, skill=20, movetime=8.0)       # pencarian panjang
    time.sleep(0.2)
    t0 = time.time()
    real_engine.cancel()
    real_engine.request("eval", board, depth=8, movetime=0.3)
    res = wait_results(real_engine, timeout=5)
    assert len(res) == 1 and res[0].kind == "eval"                    # hasil 'move' lama tidak muncul
    assert time.time() - t0 < 3                                        # pembatalan cepat, tidak menunggu 8 detik


@needs_engine
def test_real_engine_respects_repetition_history(real_engine):
    board = chess.Board()
    for uci in ["g1f3", "g8f6", "f3g1", "f6g8"] * 1:
        board.push_uci(uci)
    real_engine.request("move", board, skill=20, depth=6, movetime=0.3)
    res = wait_results(real_engine)[0]
    assert res.move in board.legal_moves


@needs_engine
def test_real_engine_selfplay_never_illegal_and_game_logic_consistent():
    eng = AIEngine(STOCKFISH)
    assert eng.ready.wait(15)
    ai = AIController(eng)
    g = ChessGame()
    try:
        for _ in range(16):
            if g.is_over:
                break
            ai.sync(g, g.turn, "beginner")           # AI memainkan kedua sisi
            move, end = None, time.time() + 8
            while move is None and time.time() < end:
                ai.tick(0.1)
                for kind, payload in ai.poll():
                    if kind == "ai_move":
                        move = payload
                time.sleep(0.02)
            assert move is not None and move in g.board.legal_moves
            g.push(move)
    finally:
        eng.shutdown()
    assert len(g.history) >= 12 and not eng._thread.is_alive()


@needs_engine
def test_engine_manager_reuses_and_refreshes_process():
    from core.ai_engine import EngineManager

    class S:
        def get(self, k):
            return ""

    m = EngineManager(S())
    a = m.get()
    assert a is m.get()
    a.ready.wait(10)
    m.refresh()
    assert not a._thread.is_alive()
    b = m.get()
    assert b is not a
    m.shutdown()
