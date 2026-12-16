"""Tes integrasi UI untuk mode AI, hint, layar setup, dan TextInput."""
import os
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import pygame
import pytest

import core.ai_engine as ai_engine
import core.settings_manager as sm
from core.ai_engine import EngineCheck, find_stockfish
from core.difficulty import DIFFICULTY_LEVELS
from core.game_state import GameMode
from tests.fakes import FakeEngine, FakeManager
from ui.components import TextInput


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    apps = []
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))

    def factory(engine=None, animation=False):
        from main import App
        from ui.components import clear_caches
        clear_caches()
        a = App()
        a.engines = FakeManager(engine)
        a.settings.set("animation", animation)
        apps.append(a)
        return a

    yield factory
    pygame.quit()
    from ui.components import clear_caches
    clear_caches()


def gs(app):
    return app.screens.screens["game"]


def frames(app, n):
    for _ in range(n):
        app.frame(1 / 60)


def start_ai(app, side="white"):
    app.start_game(GameMode.AI, side=side)
    frames(app, 30)
    return gs(app)


def click_sq(app, sq):
    pos = gs(app).board.square_rect(sq).center
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(et, pos=pos, button=1))
        app.frame(1 / 60)


def move(app, a, b):
    click_sq(app, a)
    click_sq(app, b)


def click_btn(app, btn):
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(et, pos=btn.rect.center, button=1))
        app.frame(1 / 60)


# ----------------------------------------------------------------------------- alur permainan
def test_ai_replies_after_human_move_and_blocks_input_meanwhile(make_app):
    eng = FakeEngine(hold=True)
    g = start_ai(make_app(eng), "white")
    app = g.app
    move(app, chess.E2, chess.E4)
    assert g.game.turn == chess.BLACK and g.ai.thinking and not g.board.interactive
    click_sq(app, chess.D2)                                   # klik saat AI berpikir diabaikan
    assert g.board.selected is None
    frames(app, 120)                                          # UI tetap hidup selama 2 detik "berpikir"
    assert g.ai.thinking and g.clock.elapsed[chess.BLACK] > 1.5
    eng.release()
    frames(app, 60)
    assert len(g.game.history) == 2 and g.game.history[1].mover == chess.BLACK
    assert not g.ai.thinking and g.board.interactive and g.game.turn == chess.WHITE


def test_ai_moves_first_when_human_plays_black(make_app):
    g = start_ai(make_app(FakeEngine()), "black")
    frames(g.app, 60)
    assert g.board.flipped is True and g.human_color == chess.BLACK
    assert len(g.game.history) == 1 and g.game.history[0].mover == chess.WHITE and g.game.turn == chess.BLACK
    assert g.players[chess.WHITE].is_ai and not g.players[chess.BLACK].is_ai


def test_random_side_picks_valid_color_and_new_game_rerolls(make_app):
    g = start_ai(make_app(FakeEngine()), "random")
    seen = {g.human_color}
    for _ in range(40):
        g.new_game()
        seen.add(g.human_color)
    assert seen == {chess.WHITE, chess.BLACK}


@pytest.mark.parametrize("key", list(DIFFICULTY_LEVELS))
def test_each_difficulty_sends_its_parameters(make_app, key):
    eng = FakeEngine()
    app = make_app(eng)
    app.settings.set("ai_difficulty", key)
    g = start_ai(app, "black")                                # AI jalan duluan -> permintaan 'move'
    req = next(r for r in eng.requests if r["kind"] == "move")
    lv = DIFFICULTY_LEVELS[key]
    assert (req["skill"], req["depth"], req["movetime"]) == (lv["skill_level"], lv["depth"], lv["movetime"])
    assert (req["multipv"], req["temperature"], req["random_prob"]) == (lv["multipv"], lv["temperature"], lv["random_prob"])
    assert key.capitalize() in g.players[not g.human_color].subtitle


def test_ai_card_shows_engine_name_and_level(make_app):
    app = make_app(FakeEngine())
    app.settings.set("ai_difficulty", "advanced")
    g = start_ai(app, "white")
    ai_info = g.players[chess.BLACK]
    assert ai_info.is_ai and ai_info.name == "FakeFish 1.0" and "Advanced" in ai_info.subtitle


def test_undo_takes_back_full_turn_and_redo_replays_it(make_app):
    g = start_ai(make_app(FakeEngine()), "white")
    app = g.app
    move(app, chess.E2, chess.E4)
    frames(app, 60)
    assert len(g.game.history) == 2
    click_btn(app, g.ctrl["undo"])
    assert g.game.history == [] and g.game.turn == chess.WHITE        # pemain bisa mengulang langkahnya
    assert g.ctrl["redo"].enabled
    click_btn(app, g.ctrl["redo"])
    assert len(g.game.history) == 2 and g.game.turn == chess.WHITE
    frames(app, 60)
    assert len(g.game.history) == 2                                   # AI tidak menimpa/mengulang


def test_undo_while_ai_thinking_cancels_it_and_takes_back_only_human_move(make_app):
    eng = FakeEngine(hold=True)
    g = start_ai(make_app(eng), "white")
    app = g.app
    move(app, chess.E2, chess.E4)
    assert g.ai.thinking
    click_btn(app, g.ctrl["undo"])
    assert g.game.history == [] and not g.ai.thinking and g.game.turn == chess.WHITE
    eng.release()
    frames(app, 90)
    assert g.game.history == []                                       # langkah AI yang batal tidak muncul


def test_undo_unavailable_if_only_ai_opening_move_exists(make_app):
    g = start_ai(make_app(FakeEngine()), "black")
    frames(g.app, 60)
    assert len(g.game.history) == 1 and not g.ctrl["undo"].enabled


def test_undo_animation_runs_both_plies_in_sequence(make_app):
    app = make_app(FakeEngine(), animation=True)
    g = start_ai(app, "white")
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    frames(app, 90)
    click_btn(app, g.ctrl["undo"])
    assert g.board.animating and len(g.board.animator.anims) >= 2
    frames(app, 90)
    assert not g.board.animating and g.board.hidden_squares == set() and g.game.history == []


def test_resign_in_ai_mode_means_human_loses(make_app):
    g = start_ai(make_app(FakeEngine()), "black")
    frames(g.app, 60)
    click_btn(g.app, g.ctrl["resign"])
    click_btn(g.app, g.ctrl["resign"])
    assert g.game.status.reason == "resignation" and g.game.status.winner == chess.WHITE   # AI = putih menang


def test_game_over_stops_engine_requests_and_shows_overlay(make_app):
    eng = FakeEngine()
    g = start_ai(make_app(eng, ), "white")
    g.game.reset("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2")
    g._sync_engine()
    frames(g.app, 60)                                                 # AI (hitam) membalas dengan langkah pertama berurutan
    n_before = len(eng.requests)
    g.game.reset()
    for san in ["f3", "e5", "g4", "Qh4#"]:
        g.game.push(g.game.board.parse_san(san))
    g._after_change()
    frames(g.app, 90)
    assert g.game.status.reason == "checkmate" and g.overlay_active
    assert eng.requests[-1]["kind"] != "move" or len(eng.requests) == n_before


def test_illegal_engine_move_is_dropped_not_played(make_app):
    illegal = lambda board: chess.Move.from_uci("a1a8")
    g = start_ai(make_app(FakeEngine(picker=illegal)), "black")
    frames(g.app, 120)
    assert g.game.history == [] and g.game.turn == chess.WHITE        # langkah palsu tidak pernah diterapkan


# ------------------------------------------------------------------------------------ hint & eval
def test_hint_draws_arrow_and_clears_on_next_move(make_app):
    eng = FakeEngine()
    g = start_ai(make_app(eng), "white")
    app = g.app
    assert g.ctrl["hint"].enabled
    click_btn(app, g.ctrl["hint"])
    frames(app, 5)
    assert g.board.hint == (chess.A2, chess.A3) or g.board.hint is not None
    hint = g.board.hint
    app.frame(1 / 60)                                                  # render dengan panah tanpa error
    move(app, chess.E2, chess.E4)
    assert g.board.hint is None
    assert hint is not None


def test_hint_disabled_while_ai_thinking_and_when_game_over(make_app):
    eng = FakeEngine(hold=True)
    g = start_ai(make_app(eng), "white")
    move(g.app, chess.E2, chess.E4)
    frames(g.app, 3)
    assert not g.ctrl["hint"].enabled
    g.resign()
    frames(g.app, 3)
    assert not g.ctrl["hint"].enabled


def test_eval_bar_follows_engine_score(make_app):
    eng = FakeEngine(cp=400)
    g = start_ai(make_app(eng), "white")
    frames(g.app, 90)
    assert g.ai.eval is not None and g.eval_shown > 0.7
    assert g._eval_label() == ("+4.0", True)
    eng2 = FakeEngine(cp=-600)
    g2 = start_ai(make_app(eng2), "white")
    frames(g2.app, 90)
    assert g2.eval_shown < 0.2 and g2._eval_label()[1] is False


def test_eval_falls_back_to_material_without_engine(make_app):
    app = make_app(None)
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    g = gs(app)
    assert g.ai is None and g._eval_label() == ("", False)
    for san in ["e4", "d5", "exd5"]:
        g.game.push(g.game.board.parse_san(san))
    assert g._eval_label() == ("+1", True)


# -------------------------------------------------------------------------------- error engine
def test_missing_engine_in_ai_mode_shows_problem_card(make_app):
    app = make_app(None)
    g = start_ai(app, "white")
    assert g.engine_problem and "Stockfish" in g.engine_problem and not g.board.interactive
    click_sq(app, chess.E2)
    assert g.board.selected is None
    click_btn(app, g.prob_cfg)
    frames(app, 30)
    assert app.screens.current is app.screens.screens["engine_setup"]
    assert app.screens.screens["engine_setup"].return_to == "play_setup"


def test_engine_error_during_game_shows_problem_and_menu_button_leaves(make_app):
    eng = FakeEngine(hold=True)
    g = start_ai(make_app(eng), "white")
    move(g.app, chess.E2, chess.E4)
    eng.inject_error = "proses berhenti"
    eng.request("move", g.game.board)                                  # hasil error tiba pada token berikutnya
    eng.release()
    g.ai.think_token = eng._token
    frames(g.app, 5)
    assert g.engine_problem and "proses berhenti" in g.engine_problem
    click_btn(g.app, g.prob_menu)
    frames(g.app, 30)
    assert g.app.screens.current is g.app.screens.screens["main_menu"]


def test_engine_error_in_local_mode_is_silent(make_app):
    eng = FakeEngine()
    eng.inject_error = "gagal"
    app = make_app(eng)
    app.start_game(GameMode.LOCAL)
    frames(app, 20)
    g = gs(app)
    assert g.engine_problem is None and g.ai is None and g.board.interactive
    move(app, chess.E2, chess.E4)
    assert g.game.san_list() == ["e4"]


def test_local_mode_uses_engine_only_for_evaluation(make_app):
    eng = FakeEngine()
    app = make_app(eng)
    app.start_game(GameMode.LOCAL)
    frames(app, 20)
    move(app, chess.E2, chess.E4)
    move(app, chess.E7, chess.E5)
    frames(app, 90)
    assert set(eng.kinds()) == {"eval"} and len(gs(app).game.history) == 2


# --------------------------------------------------------------------------------- layar setup
def wait_probe(app, probe, seconds=5):
    end = time.time() + seconds
    while probe.state == "checking" and time.time() < end:
        app.frame(1 / 60)
        time.sleep(0.01)


def test_play_setup_blocks_start_without_engine_then_starts_with_chosen_side(make_app, monkeypatch):
    app = make_app(FakeEngine())
    monkeypatch.setattr(ai_engine, "find_stockfish", lambda configured="": None)
    app.go_to("play_setup")
    frames(app, 30)
    ps = app.screens.screens["play_setup"]
    wait_probe(app, ps.probe)
    assert ps.probe.state == "missing" and not ps.btn_start.enabled
    click_btn(app, ps.btn_start)
    frames(app, 20)
    assert app.screens.current is ps                                       # tidak bisa mulai

    monkeypatch.setattr(ai_engine, "find_stockfish", lambda configured="": "/fake/stockfish")
    monkeypatch.setattr(ai_engine, "validate_engine", lambda path, timeout=10.0: EngineCheck(True, "ok", "FakeFish"))
    ps.on_enter()
    wait_probe(app, ps.probe)
    frames(app, 3)
    assert ps.probe.state == "ok" and ps.btn_start.enabled
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=ps.side_rects["black"].center, button=1))
    frames(app, 2)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=ps.diff_rects["expert"].center, button=1))
    frames(app, 2)
    assert ps.side == "black" and app.settings.get("ai_difficulty") == "expert"
    click_btn(app, ps.btn_start)
    frames(app, 40)
    g = gs(app)
    assert app.screens.current is g and g.mode == GameMode.AI and g.human_color == chess.BLACK


def test_engine_setup_drop_valid_file_saves_and_returns(make_app, monkeypatch):
    app = make_app(FakeEngine())
    monkeypatch.setattr(ai_engine, "validate_engine", lambda path, timeout=10.0: EngineCheck(True, "Engine siap: FakeFish", "FakeFish"))
    exe = os.path.join(os.path.dirname(__file__), "fakes.py")           # file nyata agar resolve_engine_path menerimanya
    monkeypatch.setattr(ai_engine, "resolve_engine_path", lambda t: __import__("pathlib").Path(exe))
    app.go_to("engine_setup")
    frames(app, 30)
    es = app.screens.screens["engine_setup"]
    pygame.event.post(pygame.event.Event(pygame.DROPFILE, file=exe))
    frames(app, 3)
    wait_probe(app, es.probe)
    assert es.input.text == exe and es.probe.state == "ok"
    click_btn(app, es.btn_save)
    wait_probe(app, es.probe)
    frames(app, 60)
    assert app.settings.get("stockfish_path") == exe
    assert getattr(app.engines, "refreshed", False)
    assert app.screens.current is app.screens.screens["play_setup"]


def test_engine_setup_invalid_path_is_rejected_with_message(make_app):
    app = make_app(FakeEngine())
    app.go_to("engine_setup")
    frames(app, 30)
    es = app.screens.screens["engine_setup"]
    es.input.set_text(r"C:\tidak\ada\stockfish.exe")
    click_btn(app, es.btn_save)
    wait_probe(app, es.probe)
    frames(app, 30)
    assert es.probe.state == "error" and "tidak ditemukan" in es.probe.message
    assert app.settings.get("stockfish_path") == "" and app.screens.current is es


def test_engine_setup_empty_save_clears_path_and_back_works(make_app):
    app = make_app(FakeEngine())
    app.settings.set("stockfish_path", "/old/path")
    app.go_to("engine_setup")
    frames(app, 30)
    es = app.screens.screens["engine_setup"]
    es.input.set_text("")
    click_btn(app, es.btn_save)
    frames(app, 40)
    assert app.settings.get("stockfish_path") == "" and app.screens.current is app.screens.screens["play_setup"]


@pytest.mark.skipif(find_stockfish("") is None, reason="Stockfish tidak terpasang")
def test_engine_setup_auto_detect_real_engine(make_app):
    app = make_app(FakeEngine())
    app.go_to("engine_setup")
    frames(app, 30)
    es = app.screens.screens["engine_setup"]
    click_btn(app, es.btn_auto)
    wait_probe(app, es.probe)
    assert es.probe.state == "ok" and "Stockfish" in es.probe.name and es.input.text


# --------------------------------------------------------------------------------- TextInput
def ti_event(kind, **kw):
    return pygame.event.Event(kind, **kw)


def test_text_input_editing_keys(monkeypatch):
    pygame.init()
    ti = TextInput()
    ti.rect = pygame.Rect(0, 0, 300, 40)
    ti.focus(True)
    ti.handle_event(ti_event(pygame.TEXTINPUT, text="abc"))
    assert ti.text == "abc" and ti.caret == 3
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_LEFT, mod=0, unicode="", scancode=0))
    ti.handle_event(ti_event(pygame.TEXTINPUT, text="X"))
    assert ti.text == "abXc"
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_BACKSPACE, mod=0, unicode="", scancode=0))
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_HOME, mod=0, unicode="", scancode=0))
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_DELETE, mod=0, unicode="", scancode=0))
    assert ti.text == "bc" and ti.caret == 0
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_END, mod=0, unicode="", scancode=0))
    assert ti.caret == 2
    monkeypatch.setattr("ui.components.get_clipboard_text", lambda: 'C:\\SF\\stockfish.exe\r\n')
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_a, mod=pygame.KMOD_CTRL, unicode="", scancode=0))
    ti.handle_event(ti_event(pygame.KEYDOWN, key=pygame.K_v, mod=pygame.KMOD_CTRL, unicode="", scancode=0))
    assert ti.text == "C:\\SF\\stockfish.exe"                   # paste menimpa pilihan; newline dibuang
    ti.focus(False)
    assert not ti.handle_event(ti_event(pygame.TEXTINPUT, text="zzz")) and ti.text.endswith("exe")


def test_text_input_ignores_control_chars_and_click_positions_caret():
    pygame.init()
    pygame.display.set_mode((100, 100))
    ti = TextInput("hello world")
    ti.rect = pygame.Rect(10, 10, 300, 40)
    ti.handle_event(ti_event(pygame.MOUSEBUTTONDOWN, pos=(11, 20), button=1))
    assert ti.focused and ti.caret == 0
    ti.handle_event(ti_event(pygame.TEXTINPUT, text="\t\x00ok"))
    assert ti.text == "okhello world"
    ti.handle_event(ti_event(pygame.MOUSEBUTTONDOWN, pos=(290, 20), button=1))
    assert ti.caret == len(ti.text)
    ti.handle_event(ti_event(pygame.MOUSEBUTTONDOWN, pos=(500, 500), button=1))
    assert not ti.focused


# ------------------------------------------------------------------------- Stockfish asli (end-to-end)
@pytest.mark.skipif(find_stockfish("") is None, reason="Stockfish tidak terpasang")
def test_end_to_end_with_real_stockfish(tmp_path, monkeypatch):
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))
    from main import App
    from ui.components import clear_caches
    clear_caches()
    app = App()
    app.settings.set("animation", False)
    app.settings.set("ai_difficulty", "beginner")
    try:
        app.start_game(GameMode.AI, side="white")
        frames(app, 30)
        g = gs(app)
        move(app, chess.E2, chess.E4)
        end = time.time() + 10
        while len(g.game.history) < 2 and time.time() < end:
            app.frame(1 / 60)
            time.sleep(0.01)
        assert len(g.game.history) == 2          # setiap langkah sudah divalidasi game.push (ValueError jika ilegal)
        assert g.game.history[1].mover == chess.BLACK
        assert g.players[chess.BLACK].name.startswith("Stockfish")
        # evaluasi asli dari engine muncul
        end = time.time() + 5
        while g.ai.eval is None and time.time() < end:
            app.frame(1 / 60)
            time.sleep(0.01)
        assert g.ai.eval is not None and g.ai.eval.depth > 0
        # hint asli
        click_btn(app, g.ctrl["hint"])
        end = time.time() + 6
        while g.board.hint is None and time.time() < end:
            app.frame(1 / 60)
            time.sleep(0.01)
        assert g.board.hint is not None
        frm, to = g.board.hint
        assert any(m.from_square == frm and m.to_square == to for m in g.game.board.legal_moves)
        # undo penuh satu giliran
        click_btn(app, g.ctrl["undo"])
        assert g.game.history == [] and g.game.turn == chess.WHITE
    finally:
        app.engines.shutdown()
        pygame.quit()
        clear_caches()
