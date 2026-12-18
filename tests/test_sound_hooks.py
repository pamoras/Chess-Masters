"""Tes: efek suara dipicu oleh kejadian permainan yang benar."""
import chess
import pygame
import pytest

from audio.sound_manager import sfx
from core.game_state import GameMode
from tests.fakes import FakeEngine
from tests.uihelp import click_btn, click_pos, click_sq, frames, goto, gs, move


@pytest.fixture
def calls(monkeypatch):
    log = []
    monkeypatch.setattr(sfx, "play", lambda name: log.append(name) or True)
    return log


def local(app):
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    return gs(app)


def test_move_capture_check_castle_sounds(ui_app, calls):
    app = ui_app()
    g = local(app)
    calls.clear()
    move(app, chess.E2, chess.E4)
    assert calls[-1] == "move"
    move(app, chess.D7, chess.D5)
    move(app, chess.E4, chess.D5)
    assert calls[-1] == "capture"
    g.game.reset("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    g._after_change()
    calls.clear()
    move(app, chess.E1, chess.G1)
    assert calls[-1] == "castle"
    g.game.reset("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    g._after_change()
    calls.clear()
    move(app, chess.A1, chess.A8)
    assert calls[-1] == "check"


def test_promotion_and_checkmate_sounds(ui_app, calls):
    app = ui_app()
    g = local(app)
    g.game.reset("7k/P7/8/8/8/8/8/K7 w - - 0 1")
    g._after_change()
    click_sq(app, chess.A7)
    click_sq(app, chess.A8)
    frames(app, 25)
    _, cells = g.board._promotion_layout()
    calls.clear()
    click_pos(app, dict(cells)[chess.KNIGHT].center)
    assert calls[-1] == "promote"
    g.game.reset()
    g._after_change()
    frames(app, 2)
    for a, b in [(chess.F2, chess.F3), (chess.E7, chess.E5), (chess.G2, chess.G4), (chess.D8, chess.H4)]:
        move(app, a, b)
    assert calls[-1] == "checkmate" or "checkmate" in calls
    calls.clear()
    frames(app, 120)
    assert calls.count("victory") == 1                               # tepat sekali saat overlay hasil muncul
    frames(app, 120)
    assert calls.count("victory") == 1


def test_ai_mode_victory_and_defeat_depend_on_human_side(ui_app, calls):
    for human_wins in (True, False):
        app = ui_app(FakeEngine())
        app.start_game(GameMode.AI, side="white")
        frames(app, 30)
        g = gs(app)
        g.game.reset("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1" if human_wins else "6k1/8/8/8/8/8/5PPP/r5K1 w - - 0 1")
        g._after_change()
        frames(app, 2)
        calls.clear()
        if human_wins:
            move(app, chess.A1, chess.A8)                           # manusia (putih) skakmat
        else:
            g.game.reset()
            for san in ["f3", "e5", "g4", "Qh4#"]:
                g.game.push(g.game.board.parse_san(san))
            g._after_change()
        frames(app, 150)
        assert ("victory" if human_wins else "defeat") in calls
        assert ("defeat" if human_wins else "victory") not in calls


def test_draw_sound_and_undo_and_illegal_drop(ui_app, calls):
    app = ui_app()
    g = local(app)
    g.game.reset("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")                 # stalemate
    g._after_change()
    frames(app, 120)
    assert "draw" in calls
    g.game.reset()
    g._after_change()
    frames(app, 3)
    move(app, chess.E2, chess.E4)
    calls.clear()
    g.undo()
    assert calls == ["move"]
    calls.clear()
    pa, pb = g.board.square_rect(chess.G1).center, g.board.square_rect(chess.G5).center
    for ev in (pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pa, button=1),
               pygame.event.Event(pygame.MOUSEMOTION, pos=pb, rel=(0, 0), buttons=(1, 0, 0)),
               pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pb, button=1)):
        pygame.event.post(ev)
        app.frame(1 / 60)
    assert "illegal" in calls                                        # drop ke kotak tidak legal


def test_buttons_click_sound(ui_app, calls):
    app = ui_app()
    frames(app, 30)
    menu = app.screens.screens["main_menu"]
    calls.clear()
    click_btn(app, menu.buttons[2])
    assert "click" in calls
    frames(app, 30)
    calls.clear()
    app.screens.screens["difficulty"].back.rect
    click_btn(app, app.screens.screens["difficulty"].back)
    assert calls.count("click") == 1


def test_disabled_buttons_stay_silent(ui_app, calls):
    app = ui_app()
    g = local(app)
    calls.clear()
    assert not g.ctrl["undo"].enabled
    click_btn(app, g.ctrl["undo"])
    assert calls == []
