"""Tes interaksi papan & layar game (driver SDL dummy)."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import pygame
import pytest

import core.settings_manager as sm
from core.chess_game import ChessGame


# ------------------------------------------------------------------ geometri murni
@pytest.mark.parametrize("flipped", [False, True])
def test_square_geometry_roundtrip(flipped):
    from ui.chess_board import ChessBoard
    b = ChessBoard(ChessGame(), lambda m: None)
    b.set_rect(pygame.Rect(100, 50, 512, 512))
    b.flipped = flipped
    for sq in chess.SQUARES:
        assert b.pos_to_square(b.square_rect(sq).center) == sq
    assert b.pos_to_square((99, 60)) is None and b.pos_to_square((100 + 512, 60)) is None


def test_orientation_corners():
    from ui.chess_board import ChessBoard
    b = ChessBoard(ChessGame(), lambda m: None)
    b.set_rect(pygame.Rect(0, 0, 512, 512))
    assert b.square_rect(chess.A1).bottomleft == (0, 512)      # putih di bawah
    b.flip()
    assert b.square_rect(chess.A1).topright == (512, 0)        # hitam di bawah


# ------------------------------------------------------------------- layar game
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))
    from main import App
    from ui.components import clear_caches
    clear_caches()
    a = App()
    a.engines.get = lambda: None   # tes non-AI tidak boleh menyalakan Stockfish
    a.settings.set("animation", False)  # navigasi instan
    a.start_game("local")
    yield a
    pygame.quit()
    clear_caches()


def frames(app, n=10):
    for _ in range(n):
        app.frame(1 / 60)


def gs(app):
    return app.screens.screens["game"]


def post(app, etype, pos, **kw):
    pygame.event.post(pygame.event.Event(etype, pos=pos, **kw))
    app.frame(1 / 60)


def click_sq(app, sq):
    pos = gs(app).board.square_rect(sq).center
    post(app, pygame.MOUSEBUTTONDOWN, pos, button=1)
    post(app, pygame.MOUSEBUTTONUP, pos, button=1)


def drag_sq(app, a, b):
    pa, pb = gs(app).board.square_rect(a).center, gs(app).board.square_rect(b).center
    mid = ((pa[0] + pb[0]) // 2, (pa[1] + pb[1]) // 2)
    post(app, pygame.MOUSEBUTTONDOWN, pa, button=1)
    post(app, pygame.MOUSEMOTION, mid, rel=(0, 0), buttons=(1, 0, 0))
    post(app, pygame.MOUSEMOTION, pb, rel=(0, 0), buttons=(1, 0, 0))
    post(app, pygame.MOUSEBUTTONUP, pb, button=1)


def click_btn(app, btn):
    pos = btn.rect.center
    post(app, pygame.MOUSEBUTTONDOWN, pos, button=1)
    post(app, pygame.MOUSEBUTTONUP, pos, button=1)


def test_game_screen_starts_with_standard_position(app):
    frames(app, 20)
    assert app.screens.current is gs(app)
    assert gs(app).game.board.fen() == chess.STARTING_FEN


def test_click_click_move(app):
    frames(app, 5)
    click_sq(app, chess.E2)
    assert gs(app).board.selected == chess.E2
    assert set(gs(app).board.targets) == {chess.E3, chess.E4}
    click_sq(app, chess.E4)
    assert gs(app).game.san_list() == ["e4"] and gs(app).game.turn == chess.BLACK
    assert gs(app).board.selected is None


def test_drag_and_drop_move(app):
    frames(app, 5)
    drag_sq(app, chess.G1, chess.F3)
    assert gs(app).game.san_list() == ["Nf3"]


def test_illegal_drop_cancels_and_keeps_selection(app):
    frames(app, 5)
    drag_sq(app, chess.G1, chess.G4)
    assert gs(app).game.history == []
    assert gs(app).board.selected == chess.G1


def test_cannot_select_opponent_piece_or_empty(app):
    frames(app, 5)
    click_sq(app, chess.E7)
    assert gs(app).board.selected is None
    click_sq(app, chess.E4)
    assert gs(app).board.selected is None


def test_click_selected_piece_again_deselects_and_reselect_other(app):
    frames(app, 5)
    click_sq(app, chess.E2)
    click_sq(app, chess.E2)
    assert gs(app).board.selected is None
    click_sq(app, chess.E2)
    click_sq(app, chess.D2)
    assert gs(app).board.selected == chess.D2


def test_turns_alternate_through_ui(app):
    frames(app, 5)
    for a, b in [(chess.E2, chess.E4), (chess.E7, chess.E5), (chess.G1, chess.F3), (chess.B8, chess.C6)]:
        click_sq(app, a)
        click_sq(app, b)
    assert gs(app).game.san_list() == ["e4", "e5", "Nf3", "Nc6"]


def test_promotion_modal_flow(app):
    frames(app, 5)
    g = gs(app)
    g.game.reset("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    g._after_change()
    frames(app, 3)
    click_sq(app, chess.A7)
    click_sq(app, chess.A8)
    assert g.board.promotion is not None and g.game.history == []   # menunggu pilihan
    frames(app, 25)
    _, cells = g.board._promotion_layout()
    knight_rect = dict(cells)[chess.KNIGHT]
    post(app, pygame.MOUSEBUTTONDOWN, knight_rect.center, button=1)
    post(app, pygame.MOUSEBUTTONUP, knight_rect.center, button=1)
    assert g.board.promotion is None
    assert g.game.board.piece_at(chess.A8).piece_type == chess.KNIGHT
    assert g.game.san_list()[0].startswith("a8=N")


def test_promotion_cancel_by_escape(app):
    frames(app, 5)
    g = gs(app)
    g.game.reset("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    g._after_change()
    click_sq(app, chess.A7)
    click_sq(app, chess.A8)
    assert g.board.promotion is not None
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0))
    frames(app, 2)
    assert g.board.promotion is None and g.game.history == [] and app.screens.current is g


def test_undo_redo_buttons_and_clock_restore(app):
    frames(app, 5)
    g = gs(app)
    click_sq(app, chess.E2); click_sq(app, chess.E4)
    frames(app, 60)                       # putih (nanti) & hitam berjalan; hitam jalan 1 dtk
    click_sq(app, chess.E7); click_sq(app, chess.E5)
    t_after = g.clock.snapshot()
    assert t_after[1] > 0.5
    frames(app, 30)
    click_btn(app, g.ctrl["undo"])
    assert g.game.san_list() == ["e4"]
    assert g.clock.snapshot()[1] < 0.1   # jam hitam dikembalikan ke saat sebelum langkah e5
    click_btn(app, g.ctrl["redo"])
    assert g.game.san_list() == ["e4", "e5"]


def test_flip_button_and_key(app):
    frames(app, 5)
    g = gs(app)
    assert g.board.flipped is False
    click_btn(app, g.ctrl["flip"])
    assert g.board.flipped is True
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_f, mod=0, unicode="f", scancode=0))
    frames(app, 2)
    assert g.board.flipped is False


def test_resign_needs_confirmation_then_overlay(app):
    frames(app, 5)
    g = gs(app)
    click_sq(app, chess.E2); click_sq(app, chess.E4)
    frames(app, 3)
    click_btn(app, g.ctrl["resign"])
    assert not g.game.is_over and g.pending == "resign"     # klik pertama = konfirmasi
    click_btn(app, g.ctrl["resign"])
    assert g.game.is_over and g.game.status.reason == "resignation"
    assert g.game.status.winner == chess.WHITE               # hitam yang resign
    frames(app, 40)
    assert g.overlay_active and not g.board.interactive


def test_new_game_guard_and_reset(app):
    frames(app, 5)
    g = gs(app)
    click_sq(app, chess.E2); click_sq(app, chess.E4)
    frames(app, 3)
    click_btn(app, g.ctrl["new"])
    assert g.game.history and g.pending == "new"
    click_btn(app, g.ctrl["new"])
    assert g.game.history == [] and g.game.board.fen() == chess.STARTING_FEN
    assert g.clock.snapshot()[0] < 0.1 and g.clock.snapshot()[1] == 0.0   # jam di-reset (toleransi 1 frame)


def test_confirmation_expires(app):
    frames(app, 5)
    g = gs(app)
    click_sq(app, chess.E2); click_sq(app, chess.E4)
    click_btn(app, g.ctrl["restart"])
    assert g.pending == "restart"
    frames(app, 200)
    assert g.pending is None and g.game.history


def test_checkmate_shows_overlay_and_blocks_board(app):
    frames(app, 5)
    g = gs(app)
    for a, b in [(chess.F2, chess.F3), (chess.E7, chess.E5), (chess.G2, chess.G4), (chess.D8, chess.H4)]:
        click_sq(app, a); click_sq(app, b)
    assert g.game.status.reason == "checkmate"
    frames(app, 40)
    assert g.overlay_active
    click_sq(app, chess.A2)                      # input papan diabaikan
    assert g.board.selected is None
    click_btn(app, g.over_view)
    assert not g.overlay_active
    click_btn(app, g.ctrl["undo"])   # undo membuka kembali permainan
    assert not g.game.is_over


def test_history_scrolls_and_stays_within_bounds(app, monkeypatch):
    frames(app, 5)
    g = gs(app)
    for san in ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "Be7", "Re1", "b5", "Bb3", "d6",
                "c3", "O-O", "h3", "Nb8", "d4", "Nbd7", "Nbd2", "Bb7", "Bc2", "Re8"]:
        g.game.push(g.game.board.parse_san(san))
    g._after_change()
    frames(app, 40)
    assert g._max_scroll() > 0 and g.hscroll == pytest.approx(g._max_scroll(), abs=2)
    pos = g.history_rect.center
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: pos)  # driver dummy tidak punya kursor
    pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=100, flipped=False))
    frames(app, 30)
    assert g.hscroll_target == 0


def test_esc_returns_to_menu_when_nothing_to_lose(app):
    frames(app, 5)
    app.settings.set("animation", False)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0))
    frames(app, 3)
    assert app.screens.current is app.screens.screens["main_menu"]


def test_resize_relayouts_board(app):
    frames(app, 5)
    g = gs(app)
    before = g.board.rect.copy()
    pygame.event.post(pygame.event.Event(pygame.VIDEORESIZE, w=1600, h=900, size=(1600, 900)))
    frames(app, 3)
    assert g.board.rect.w > before.w and g.board.rect.w % 8 == 0
    assert g.panel.right <= 1600
