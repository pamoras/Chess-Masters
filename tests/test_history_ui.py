"""Tes Tahap 7: simpan otomatis, lanjutkan permainan, Game History, dan Review."""
import io

import chess
import chess.pgn
import pygame

from core.game_state import GameMode
from tests.fakes import FakeEngine
from tests.uihelp import (add_game, click_btn, click_pos, click_sq, cur_name, frames, goto, gs, key, move, screen, typed)

MATE = ["f3", "e5", "g4", "Qh4#"]


def fen_after(sans):
    b = chess.Board()
    for san in sans:
        b.push_san(san)
    return b.fen()


# ------------------------------------------------------------------------------ simpan otomatis
def test_first_move_creates_record_and_every_change_updates_it(ui_app):
    app = ui_app()
    app.start_game(GameMode.LOCAL, white="Budi", black="Ani")
    frames(app, 30)
    assert app.repo.count() == 0                                   # permainan kosong tidak disimpan
    move(app, chess.E2, chess.E4)
    rec = app.repo.list()[0]
    assert app.repo.count() == 1 and rec.mode == "local" and (rec.white_name, rec.black_name) == ("Budi", "Ani")
    assert rec.moves_san == ["e4"] and rec.termination == "in_progress" and not rec.finished
    move(app, chess.E7, chess.E5)
    rec2 = app.repo.list()[0]
    assert rec2.id == rec.id and rec2.moves_san == ["e4", "e5"] and rec2.final_fen == gs(app).game.board.fen()
    gs(app).undo()
    assert app.repo.get(rec.id).moves_san == ["e4"] and app.repo.count() == 1


def test_empty_record_removed_when_leaving_but_played_game_kept(ui_app):
    app = ui_app()
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    gs(app).undo()
    assert app.repo.count() == 1                                   # sementara masih ada (bisa Redo)
    key(app, pygame.K_ESCAPE)
    frames(app, 30)
    assert cur_name(app) == "main_menu" and app.repo.count() == 0  # keluar dengan 0 langkah -> baris dihapus
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    move(app, chess.D2, chess.D4)
    gs(app).new_game()                                             # New Game: yang lama tetap tersimpan
    move(app, chess.E2, chess.E4)
    assert app.repo.count() == 2


def test_checkmate_and_resign_are_recorded_as_finished(ui_app):
    app = ui_app()
    app.start_game(GameMode.LOCAL, white="Budi", black="Ani")
    frames(app, 30)
    for a, b in [(chess.F2, chess.F3), (chess.E7, chess.E5), (chess.G2, chess.G4), (chess.D8, chess.H4)]:
        move(app, a, b)
    rec = app.repo.list()[0]
    assert rec.finished and rec.result == "0-1" and rec.termination == "checkmate" and rec.end_time
    assert rec.moves_san[-1] == "Qh4#" and rec.final_fen == gs(app).game.board.fen()
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    gs(app).resign()
    assert app.repo.list()[0].termination == "resignation" and app.repo.list()[0].result == "1-0"


def test_ai_game_saves_color_difficulty_and_resumes_with_the_saved_level(ui_app):
    eng = FakeEngine(hold=True)
    app = ui_app(eng)
    app.settings.set("ai_difficulty", "beginner")
    app.start_game(GameMode.AI, side="white")
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    rec = app.repo.list()[0]
    assert rec.mode == "ai" and rec.human_color == "white" and rec.ai_difficulty == "beginner"
    assert rec.black_name.startswith("FakeFish") and rec.player_name == "You"
    app.settings.set("ai_difficulty", "expert")                    # setelan berubah setelah game dibuat
    gs(app)._to_menu()
    frames(app, 30)
    eng.requests.clear()
    gs(app).load_record(app.repo.get(rec.id))                      # lanjutkan
    frames(app, 5)
    g = gs(app)
    assert g.mode == GameMode.AI and g.human_color == chess.WHITE and g.difficulty == "beginner"
    move_req = [r for r in eng.requests if r["kind"] == "move"][-1]
    assert move_req["temperature"] == 300 and move_req["depth"] == 1          # level Beginner, bukan Expert
    assert g.record_id == rec.id and g.ai.thinking                             # giliran AI -> langsung berpikir


def test_resume_unfinished_local_game_continues_same_row(ui_app):
    app = ui_app()
    app.start_game(GameMode.LOCAL, white="Budi", black="Ani")
    frames(app, 30)
    for a, b in [(chess.E2, chess.E4), (chess.E7, chess.E5), (chess.G1, chess.F3)]:
        move(app, a, b)
    frames(app, 60)
    elapsed_before = gs(app).clock.snapshot()
    rid = app.repo.list()[0].id
    gs(app)._to_menu()
    frames(app, 30)
    hs = goto(app, "history")
    assert [r.id for r in hs.records] == [rid] and hs.selected_id == rid and not hs.selected.finished
    hs.btn_continue.rect  # tombol dibuat saat draw
    click_btn(app, hs.btn_continue)
    frames(app, 30)
    g = gs(app)
    assert cur_name(app) == "game" and g.game.san_list() == ["e4", "e5", "Nf3"] and g.record_id == rid
    assert g.game.turn == chess.BLACK and g.players[chess.WHITE].name == "Budi"
    assert abs(g.clock.elapsed[chess.WHITE] - elapsed_before[0]) < 1.0
    move(app, chess.B8, chess.C6)
    assert app.repo.count() == 1 and app.repo.get(rid).moves_san == ["e4", "e5", "Nf3", "Nc6"]


def test_practice_game_resumes_from_custom_fen(ui_app):
    app = ui_app()
    fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
    app.start_game(GameMode.PRACTICE, fen=fen)
    frames(app, 30)
    move(app, chess.A1, chess.A5)
    rid = app.repo.list()[0].id
    gs(app)._to_menu()
    gs(app).load_record(app.repo.get(rid))
    assert gs(app).game.start_fen == fen and gs(app).game.san_list() == ["Ra5"] and gs(app)._start_fen == fen
    gs(app).restart()
    assert gs(app).game.board.fen() == fen


# ------------------------------------------------------------------------------- Game History
def test_history_lists_filters_searches_and_selects(ui_app):
    app = ui_app()
    add_game(app.repo, "ai", "Budi", "Stockfish 16", ["e4"], human_color="white", difficulty="beginner")
    add_game(app.repo, "local", "Citra", "Dewi", ["d4", "d5"])
    add_game(app.repo, "practice", "White", "Black", ["c4"])
    hs = goto(app, "history")
    assert len(hs.records) == 3 and len(hs.row_rects) == 3
    click_pos(app, hs.tab_rects["ai"].center)
    assert [r.mode for r in hs.records] == ["ai"]
    click_pos(app, hs.tab_rects[None].center)
    click_pos(app, hs.search.rect.center)
    typed(app, "citra")
    frames(app, 3)
    assert [r.white_name for r in hs.records] == ["Citra"]
    hs.search.set_text("")
    frames(app, 3)
    assert len(hs.records) == 3
    first = hs.selected_id
    key(app, pygame.K_DOWN)
    assert hs.selected_id != first
    key(app, pygame.K_UP)
    assert hs.selected_id == first
    frames(app, 5)                                                 # menggambar semua baris + pratinjau tanpa error


def test_history_empty_state_and_missing_database_do_not_crash(ui_app):
    app = ui_app()
    hs = goto(app, "history")
    assert hs.records == [] and hs.selected is None
    frames(app, 3)
    hs.search.set_text("tidak ada")
    frames(app, 3)
    app.repo = None                                                # DB gagal dibuka
    hs.reload()
    frames(app, 3)
    assert hs.records == []


def test_history_delete_needs_confirmation_and_clear_all(ui_app):
    app = ui_app()
    a = add_game(app.repo, "local", "A", "B", ["e4"])
    b = add_game(app.repo, "local", "C", "D", ["d4"])
    hs = goto(app, "history")
    assert hs.selected_id == b                                     # terbaru dulu
    click_btn(app, hs.btn_delete)
    assert app.repo.count() == 2 and hs.confirm == "delete"
    click_btn(app, hs.btn_delete)
    assert app.repo.count() == 1 and app.repo.get(b) is None and hs.selected_id == a
    frames(app, 200)
    click_btn(app, hs.btn_clear)
    assert app.repo.count() == 1
    click_btn(app, hs.btn_clear)
    assert app.repo.count() == 0 and hs.records == []


def test_history_confirmation_expires(ui_app):
    app = ui_app()
    add_game(app.repo, "local", "A", "B", ["e4"])
    hs = goto(app, "history")
    click_btn(app, hs.btn_delete)
    frames(app, 220)
    assert hs.confirm == "" and app.repo.count() == 1


def test_history_export_pgn_writes_valid_file(ui_app, tmp_path):
    app = ui_app()
    add_game(app.repo, "local", "Budi", "Ani", ["e4", "e5", "Nf3"])
    hs = goto(app, "history")
    click_btn(app, hs.btn_export)
    files = list((tmp_path / "exports").glob("*.pgn"))
    assert len(files) == 1 and "Budi-vs-Ani" in files[0].name
    game = chess.pgn.read_game(io.StringIO(files[0].read_text(encoding="utf-8")))
    assert game.headers["White"] == "Budi" and [m.uci() for m in game.mainline_moves()] == ["e2e4", "e7e5", "g1f3"]
    assert "disimpan" in hs.toast and hs.toast_t > 0


def test_history_double_click_and_enter_open_review(ui_app):
    app = ui_app()
    add_game(app.repo, "local", "Budi", "Ani", ["e4", "e5"])
    hs = goto(app, "history")
    rect = hs.row_rects[0][0]
    click_pos(app, rect.center)
    click_pos(app, rect.center)
    frames(app, 30)
    assert cur_name(app) == "review"
    key(app, pygame.K_ESCAPE)
    frames(app, 30)
    assert cur_name(app) == "history"
    key(app, pygame.K_RETURN)
    frames(app, 30)
    assert cur_name(app) == "review"


def test_corrupt_record_is_reported_not_opened(ui_app):
    app = ui_app()
    gid = add_game(app.repo, "local", "A", "B", ["e4"])
    app.repo.db.execute("UPDATE games SET moves_uci='e2e4 e2e4', termination='in_progress' WHERE id=?", (gid,))
    hs = goto(app, "history")
    click_btn(app, hs.btn_review)
    frames(app, 30)
    assert cur_name(app) == "history" and "rusak" in hs.toast
    click_btn(app, hs.btn_continue)
    frames(app, 30)
    assert cur_name(app) == "history"


# ------------------------------------------------------------------------------------- Review
def open_review(app, **kw):
    gid = add_game(app.repo, **kw)
    hs = goto(app, "history")
    hs.selected_id = gid
    click_btn(app, hs.btn_review)
    frames(app, 30)
    return screen(app, "review")


def test_review_navigation_buttons_keys_and_cell_click(ui_app):
    app = ui_app()
    rv = open_review(app, mode="local", white="Budi", black="Ani", sans=["e4", "e5", "Nf3", "Nc6", "Bb5"])
    assert cur_name(app) == "review" and rv.ply == rv.total == 5
    click_btn(app, rv.btns["prev"])
    assert rv.ply == 4 and rv.game.board.fen() == fen_after(["e4", "e5", "Nf3", "Nc6"])
    click_btn(app, rv.btns["first"])
    assert rv.ply == 0 and rv.game.board.fen() == chess.STARTING_FEN and not rv.btns["prev"].enabled
    click_btn(app, rv.btns["next"])
    assert rv.ply == 1 and rv.game.san_list() == ["e4"]
    key(app, pygame.K_END)
    assert rv.ply == 5
    key(app, pygame.K_LEFT)
    key(app, pygame.K_LEFT)
    assert rv.ply == 3
    key(app, pygame.K_HOME)
    key(app, pygame.K_RIGHT)
    assert rv.ply == 1
    frames(app, 3)                                                  # gambar daftar langkah -> cell_rects tersedia
    cell, ply = rv.cell_rects[3]
    click_pos(app, cell.center)
    assert rv.ply == ply == 4 and rv.game.board.fen() == fen_after(["e4", "e5", "Nf3", "Nc6"])


def test_review_position_matches_replayed_game_at_every_ply(ui_app):
    app = ui_app()
    sans = ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6"]
    rv = open_review(app, mode="local", sans=sans)
    ref = chess.Board()
    fens = [ref.fen()]
    for s in sans:
        ref.push_san(s)
        fens.append(ref.fen())
    for ply in list(range(len(sans) + 1)) + [3, 0, 8, 5]:
        rv.goto(ply, animate=False)
        assert rv.game.board.fen() == fens[ply]


def test_review_autoplay_runs_forward_and_stops_at_end(ui_app):
    app = ui_app()
    rv = open_review(app, mode="local", sans=["e4", "e5", "Nf3"])
    rv.goto(0, animate=False)
    key(app, pygame.K_SPACE)
    assert rv.playing
    frames(app, 90)
    assert rv.ply >= 1
    frames(app, 200)
    assert rv.ply == 3 and not rv.playing
    key(app, pygame.K_SPACE)                                        # di akhir: mulai lagi dari awal
    assert rv.playing and rv.ply == 0


def test_review_animates_single_steps_when_animation_on(ui_app):
    app = ui_app(animation=True)
    rv = open_review(app, mode="local", sans=["e4", "e5", "Nf3"])
    frames(app, 40)
    click_btn(app, rv.btns["prev"])
    assert rv.board.animating and rv.ply == 2
    frames(app, 60)
    assert not rv.board.animating and rv.board.hidden_squares == set()
    rv.goto(0)                                                      # lompat jauh: tanpa animasi
    assert not rv.board.animating


def test_review_orientation_follows_human_color_and_flip(ui_app):
    app = ui_app()
    rv = open_review(app, mode="ai", white="Stockfish 16", black="Budi", sans=["e4"], human_color="black",
                     difficulty="advanced", player_name="Budi")
    assert rv.board.flipped is True
    click_btn(app, rv.btns["flip"])
    assert rv.board.flipped is False


def test_review_continue_only_for_unfinished_and_resumes(ui_app):
    app = ui_app()
    rv = open_review(app, mode="local", white="Budi", black="Ani", sans=["e4", "e5"])
    gid = rv.rec.id
    assert rv._can_continue()
    click_btn(app, rv.btns["continue"])
    frames(app, 30)
    assert cur_name(app) == "game" and gs(app).record_id == gid and gs(app).game.san_list() == ["e4", "e5"]
    app2 = ui_app()
    rv2 = open_review(app2, mode="local", sans=MATE)
    assert rv2.rec.finished and not rv2._can_continue()
    click_btn(app2, rv2.btns["continue"])
    frames(app2, 20)
    assert cur_name(app2) == "review"                               # tombol tak berfungsi untuk game selesai


def test_review_export_pgn_and_return_target(ui_app, tmp_path):
    app = ui_app()
    rv = open_review(app, mode="local", white="Budi", black="Ani", sans=["e4", "e5"])
    click_btn(app, rv.btns["export"])
    assert "disimpan" in rv.message and len(list((tmp_path / "exports").glob("*.pgn"))) == 1
    click_btn(app, rv.btns["back"])
    frames(app, 30)
    assert cur_name(app) == "history"
