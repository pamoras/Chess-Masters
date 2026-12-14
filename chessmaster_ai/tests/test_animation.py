"""Tes sistem animasi: metadata langkah, susunan animasi, siklus hidup, dan integrasi UI."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import pygame
import pytest

import core.settings_manager as sm
from animations.piece_animation import (AnimationManager, Burst, FadeAnim, MoveAnim, PromotionPop, Ripple,
                                        build_move_animations)
from core.chess_game import ChessGame


def push(game, san):
    return game.push(game.board.parse_san(san))


def run_manager(mgr, seconds, dt=1 / 60):
    for _ in range(int(seconds / dt)):
        mgr.update(dt)


# ---------------------------------------------------------- metadata MoveRecord
def test_record_castling_rook_squares():
    g = ChessGame()
    for san in ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]:
        push(g, san)
    rec = push(g, "O-O")
    assert rec.rook_move == (chess.H1, chess.F1)
    g2 = ChessGame("r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R b KQkq - 0 1")
    assert push(g2, "O-O-O").rook_move == (chess.A8, chess.D8)


def test_record_en_passant_captured_square_and_promotion():
    g = ChessGame()
    for san in ["e4", "a6", "e5", "d5"]:
        push(g, san)
    rec = push(g, "exd6")
    assert rec.captured_sq == chess.D5 and rec.move.to_square == chess.D6
    g2 = ChessGame("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    rec2 = g2.push(chess.Move.from_uci("a7a8q"))
    assert rec2.moved.piece_type == chess.PAWN and rec2.promotion == chess.Piece(chess.QUEEN, chess.WHITE)
    assert not rec2.gives_check
    g3 = ChessGame("7k/P7/8/8/8/8/8/K7 w - - 0 1")
    assert g3.push(chess.Move.from_uci("a7a8q")).gives_check       # Qa8+ sepanjang rank 8


# ------------------------------------------------------------- susunan animasi
def test_plain_move_hides_destination_until_done():
    g = ChessGame()
    rec = push(g, "e4")
    mgr = AnimationManager()
    mgr.add(*build_move_animations(rec))
    assert mgr.busy() and mgr.hidden() == {chess.E4}
    run_manager(mgr, 1.0)
    assert not mgr.busy() and mgr.hidden() == set() and mgr.anims == []


def test_capture_adds_fade_and_burst_and_hides_nothing_extra():
    g = ChessGame()
    for san in ["e4", "d5"]:
        push(g, san)
    rec = push(g, "exd5")
    anims = build_move_animations(rec)
    kinds = [type(a) for a in anims]
    assert kinds.count(MoveAnim) == 1 and kinds.count(FadeAnim) == 1 and kinds.count(Burst) == 1
    mgr = AnimationManager(); mgr.add(*anims)
    assert mgr.hidden() == {chess.D5}            # hanya tujuan langkah; bidak termakan sudah tidak ada di papan
    run_manager(mgr, 1.5)
    assert mgr.anims == [] and mgr.hidden() == set()


def test_en_passant_fade_is_on_captured_pawn_square():
    g = ChessGame()
    for san in ["e4", "a6", "e5", "d5"]:
        push(g, san)
    rec = push(g, "exd6")
    fade = next(a for a in build_move_animations(rec) if isinstance(a, FadeAnim))
    assert fade.sq == chess.D5 and not fade.fade_in


def test_castling_animates_king_and_rook():
    g = ChessGame()
    for san in ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]:
        push(g, san)
    rec = push(g, "O-O")
    moves = [a for a in build_move_animations(rec) if isinstance(a, MoveAnim)]
    assert {(a.src, a.dst) for a in moves} == {(chess.E1, chess.G1), (chess.H1, chess.F1)}
    mgr = AnimationManager(); mgr.add(*moves)
    assert mgr.hidden() == {chess.G1, chess.F1}


def test_promotion_chain_pop_follows_move_without_gap():
    g = ChessGame("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    rec = g.push(chess.Move.from_uci("a7a8q"))
    mgr = AnimationManager(); mgr.add(*build_move_animations(rec, check_sq=chess.H7))
    assert not any(isinstance(a, PromotionPop) for a in mgr.anims)
    seen_pop, gap = False, False
    for _ in range(120):
        mgr.update(1 / 60)
        has_pop = any(isinstance(a, PromotionPop) for a in mgr.anims)
        seen_pop |= has_pop
        if seen_pop and not has_pop:
            break
        if mgr.busy() or has_pop:
            gap |= chess.A8 not in mgr.hidden()    # tidak boleh ada frame di mana bidak asli muncul sesaat
    assert seen_pop and not gap
    assert mgr.hidden() == set()


def test_undo_reverse_hides_origin_and_fades_captured_back_in():
    g = ChessGame()
    for san in ["e4", "d5"]:
        push(g, san)
    rec = push(g, "exd5")
    g.undo(1)                                        # papan sudah kembali: pion putih di e4, pion hitam di d5
    anims = build_move_animations(rec, reverse=True)
    mv = next(a for a in anims if isinstance(a, MoveAnim))
    fade = next(a for a in anims if isinstance(a, FadeAnim))
    assert (mv.src, mv.dst) == (chess.D5, chess.E4) and fade.fade_in and fade.sq == chess.D5
    mgr = AnimationManager(); mgr.add(*anims)
    assert mgr.hidden() == {chess.E4, chess.D5}
    run_manager(mgr, 1.5)
    assert mgr.hidden() == set()


def test_check_adds_ripple_with_more_rings_for_mate():
    g = ChessGame()
    for san in ["f3", "e5", "g4"]:
        push(g, san)
    rec = push(g, "Qh4#")
    rip = next(a for a in build_move_animations(rec, check_sq=chess.E1, mate=True) if isinstance(a, Ripple))
    assert rip.rings == 3
    assert not any(isinstance(a, Ripple) for a in build_move_animations(rec, reverse=True, check_sq=chess.E1))


def test_ripple_and_burst_do_not_block_busy():
    mgr = AnimationManager()
    mgr.add(Ripple(chess.E1), Burst(chess.D5))
    assert not mgr.busy()


def test_disabled_manager_ignores_animations():
    g = ChessGame()
    rec = push(g, "e4")
    mgr = AnimationManager(); mgr.enabled = False
    mgr.add(*build_move_animations(rec))
    assert mgr.anims == [] and not mgr.busy() and mgr.hidden() == set()


# --------------------------------------------------------------- integrasi UI
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))
    from main import App
    from ui.components import clear_caches
    clear_caches()
    a = App()
    a.engines.get = lambda: None   # tes non-AI tidak boleh menyalakan Stockfish
    a.settings.set("animation", True)
    a.start_game("local")
    for _ in range(40):          # lewati fade transisi
        a.frame(1 / 60)
    yield a
    pygame.quit()
    clear_caches()


def gs(app):
    return app.screens.screens["game"]


def frames(app, n):
    for _ in range(n):
        app.frame(1 / 60)


def click_sq(app, sq):
    pos = gs(app).board.square_rect(sq).center
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(et, pos=pos, button=1))
        app.frame(1 / 60)


def move(app, a, b):
    click_sq(app, a)
    click_sq(app, b)


def test_move_animates_but_state_is_updated_immediately(app):
    g = gs(app)
    move(app, chess.E2, chess.E4)
    assert g.game.san_list() == ["e4"] and g.game.turn == chess.BLACK    # validasi tidak menunggu animasi
    assert g.board.animating and chess.E4 in g.board.hidden_squares
    frames(app, 60)
    assert not g.board.animating and g.board.hidden_squares == set()


def test_can_move_again_while_previous_animation_runs(app):
    g = gs(app)
    move(app, chess.E2, chess.E4)
    assert g.board.animating
    move(app, chess.E7, chess.E5)      # langsung, saat animasi e4 masih berjalan
    assert g.game.san_list() == ["e4", "e5"]
    frames(app, 60)
    assert not g.board.animating and g.board.hidden_squares == set()


def test_undo_animates_back_and_clears(app):
    g = gs(app)
    move(app, chess.E2, chess.E4)
    frames(app, 40)
    g.undo()
    assert g.game.san_list() == [] and g.board.animating and chess.E2 in g.board.hidden_squares
    frames(app, 40)
    assert g.board.hidden_squares == set()


def test_animation_setting_off_means_no_animation(app):
    g = gs(app)
    app.settings.set("animation", False)
    frames(app, 2)
    move(app, chess.E2, chess.E4)
    assert not g.board.animating and g.board.hidden_squares == set()


def test_overlay_waits_for_last_move_animation_then_fades_in(app):
    g = gs(app)
    for a, b in [(chess.F2, chess.F3), (chess.E7, chess.E5), (chess.G2, chess.G4)]:
        move(app, a, b)
    frames(app, 60)
    move(app, chess.D8, chess.H4)
    assert g.game.status.reason == "checkmate" and g.board.animating
    frames(app, 12)
    assert g.overlay_t == 0.0                       # belum muncul selama animasi/jeda
    frames(app, 90)
    assert g.overlay_t > 0.5
    frames(app, 60)
    assert g.overlay_t == 1.0 and g._blur is not None   # blur snapshot dibuat


def test_new_game_clears_running_animations(app):
    g = gs(app)
    move(app, chess.E2, chess.E4)
    g.restart()
    assert not g.board.animating and g.board.hidden_squares == set()


def test_animation_frames_render_without_error_in_all_states(app):
    g = gs(app)
    g.game.reset("r3k2r/pPpp1ppp/8/8/8/8/PPPP1PPP/R3K2R w KQkq - 0 1")
    g._after_change()
    # rokade putih, kemudian hitam rokade, kemudian promosi dengan capture
    move(app, chess.E1, chess.C1)
    frames(app, 8)
    move(app, chess.E8, chess.G8)
    frames(app, 8)
    move(app, chess.B7, chess.A8)
    frames(app, 3)
    assert g.board.promotion is not None
    _, cells = g.board._promotion_layout()
    frames(app, 25)
    pos = dict(cells)[chess.QUEEN].center
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(et, pos=pos, button=1))
        app.frame(1 / 60)
    for _ in range(90):                      # render seluruh siklus animasi, termasuk PromotionPop & ripple
        app.frame(1 / 60)
    assert g.board.hidden_squares == set()
    assert g.game.board.piece_at(chess.A8) == chess.Piece(chess.QUEEN, chess.WHITE)
