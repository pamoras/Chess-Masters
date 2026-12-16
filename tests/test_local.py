"""Tes Tahap 6: Local Multiplayer (nama, auto-flip) dan Practice Mode (FEN, notasi, undo, tanpa jam)."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import pygame
import pytest

import core.settings_manager as sm
from core.chess_rules import validate_fen
from core.game_state import GameMode
from tests.fakes import FakeEngine, FakeManager
from ui.components import TextInput, Toggle


# ------------------------------------------------------------------------------ validasi FEN
def test_validate_fen_cases():
    ok, msg, fen = validate_fen("")
    assert ok and fen is None and "standar" in msg
    ok, msg, fen = validate_fen("8/8/8/4k3/8/8/4P3/4K3")            # hanya penempatan bidak: dilengkapi otomatis
    assert ok and fen == "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1" and "White to move" in msg and "langkah legal" in msg
    assert not validate_fen("bukan fen sama sekali")[0]
    assert "raja" in validate_fen("8/8/8/8/8/8/8/4K3 w - - 0 1")[1]                      # raja hitam tidak ada
    assert "pion" in validate_fen("P7/8/8/4k3/8/8/8/4K3 w - - 0 1")[1]                   # pion di baris terakhir
    assert "skak" in validate_fen("4k3/8/8/8/8/8/4r3/4K3 b - - 0 1")[1]                  # lawan sedang diskak
    ok, msg, fen = validate_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")                        # stalemate: valid tapi berakhir
    assert ok and "berakhir" in msg and fen


def test_new_settings_keys_exist():
    assert sm.DEFAULTS["player2_name"] == "Player 2" and sm.DEFAULTS["auto_flip"] is False


# ------------------------------------------------------------------------------ komponen
def test_text_input_max_len_truncates_typing_and_paste(monkeypatch):
    pygame.init()
    t = TextInput(max_len=5)
    t.focus(True)
    t.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="abcdefgh"))
    assert t.text == "abcde"
    t.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="z"))
    assert t.text == "abcde"


def test_toggle_click_and_callback():
    pygame.init()
    seen = []
    tg = Toggle("x", False, on_change=seen.append)
    tg.rect = pygame.Rect(10, 10, 300, 56)
    assert not tg.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(500, 500), button=1))
    assert tg.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(20, 20), button=1))
    assert tg.value is True and seen == [True]
    tg.update(0.5, (0, 0))
    assert tg.anim > 0.99


# -------------------------------------------------------------------------------- fixture & helper
@pytest.fixture
def make_app(tmp_path, monkeypatch):
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))

    def factory(engine=None, animation=False):
        from main import App
        from ui.components import clear_caches
        clear_caches()
        a = App()
        a.engines = FakeManager(engine)
        a.settings.set("animation", animation)
        return a

    yield factory
    pygame.quit()
    from ui.components import clear_caches
    clear_caches()


def frames(app, n):
    for _ in range(n):
        app.frame(1 / 60)


def gs(app):
    return app.screens.screens["game"]


def ls(app):
    return app.screens.screens["local_setup"]


def key(app, k, mod=0):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod, unicode="", scancode=0))
    app.frame(1 / 60)


def typed(app, text):
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=text))
    app.frame(1 / 60)


def click_pos(app, pos):
    for et in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(et, pos=pos, button=1))
        app.frame(1 / 60)


def click_btn(app, btn):
    click_pos(app, btn.rect.center)


def click_sq(app, sq):
    click_pos(app, gs(app).board.square_rect(sq).center)


def move(app, a, b):
    click_sq(app, a)
    click_sq(app, b)


def open_setup(app):
    app.go_to("local_setup")
    frames(app, 30)
    return ls(app)


def start_local(app, **kw):
    app.start_game(GameMode.LOCAL, **kw)
    frames(app, 30)
    return gs(app)


def start_practice(app, fen=None):
    app.start_game(GameMode.PRACTICE, fen=fen)
    frames(app, 30)
    return gs(app)


# ---------------------------------------------------------------------------------- layar setup
def test_setup_two_players_default_start(make_app):
    app = make_app()
    s = open_setup(app)
    assert s.mode == GameMode.LOCAL and s.name1.text == "Player 1" and s.name2.text == "Player 2"
    click_btn(app, s.btn_start)
    frames(app, 30)
    g = gs(app)
    assert app.screens.current is g and g.mode == GameMode.LOCAL
    assert g.players[chess.WHITE].name == "Player 1" and g.players[chess.BLACK].name == "Player 2"
    assert g.auto_flip is False


def test_setup_custom_names_persist_and_blank_falls_back(make_app):
    app = make_app()
    s = open_setup(app)
    click_pos(app, s.name1.rect.center)
    key(app, pygame.K_a, pygame.KMOD_CTRL)
    typed(app, "Budi")
    key(app, pygame.K_TAB)
    assert s.name2.focused and not s.name1.focused
    key(app, pygame.K_a, pygame.KMOD_CTRL)
    typed(app, "Ani dengan nama yang sangat panjang sekali")
    assert len(s.name2.text) == 16                                   # max_len
    key(app, pygame.K_RETURN)                                        # Enter di kolom = mulai
    frames(app, 30)
    g = gs(app)
    assert app.screens.current is g
    assert g.players[chess.WHITE].name == "Budi" and g.players[chess.BLACK].name == "Ani dengan nama"      # dipotong 16 karakter lalu di-strip
    assert app.settings.get("player_name") == "Budi" and app.settings.get("player2_name") == g.players[chess.BLACK].name
    # nama dikosongkan -> kembali ke default
    app.go_to("local_setup")
    frames(app, 30)
    s = ls(app)
    s.name1.set_text("   ")
    s.name2.set_text("")
    click_btn(app, s.btn_start)
    frames(app, 30)
    assert gs(app).players[chess.WHITE].name == "Player 1" and gs(app).players[chess.BLACK].name == "Player 2"


def test_setup_auto_flip_toggle_is_saved_and_applied(make_app):
    app = make_app()
    s = open_setup(app)
    click_pos(app, s.flip.rect.center)
    assert s.flip.value is True
    click_btn(app, s.btn_start)
    frames(app, 30)
    assert gs(app).auto_flip is True and app.settings.get("auto_flip") is True


def test_setup_practice_invalid_fen_blocks_start_valid_fen_starts(make_app):
    app = make_app()
    s = open_setup(app)
    click_pos(app, s.mode_rects[GameMode.PRACTICE].center)
    frames(app, 3)
    assert s.mode == GameMode.PRACTICE and s.btn_start.enabled                 # kosong = posisi standar
    click_pos(app, s.fen.rect.center) if s.fen.rect.w > 0 else None
    s.fen.focus(True)
    typed(app, "ini bukan fen")
    frames(app, 3)
    assert not s.fen_state[0] and not s.btn_start.enabled
    click_btn(app, s.btn_start)
    frames(app, 20)
    assert app.screens.current is s                                            # tidak mulai
    s.fen.set_text("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
    frames(app, 3)
    assert s.fen_state[0] and s.btn_start.enabled
    click_btn(app, s.btn_start)
    frames(app, 30)
    g = gs(app)
    assert g.mode == GameMode.PRACTICE and g.game.board.fen() == "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def test_setup_escape_unfocuses_first_then_goes_back(make_app):
    app = make_app()
    s = open_setup(app)
    click_pos(app, s.name1.rect.center)
    assert s.name1.focused
    key(app, pygame.K_ESCAPE)
    assert not s.name1.focused and app.screens.current is s
    key(app, pygame.K_ESCAPE)
    frames(app, 30)
    assert app.screens.current is app.screens.screens["main_menu"]


# -------------------------------------------------------------------------------- auto-flip
def test_auto_flip_follows_turn_after_each_move(make_app):
    app = make_app()
    g = start_local(app, auto_flip=True)
    assert g.board.flipped is False
    move(app, chess.E2, chess.E4)
    frames(app, 40)
    assert g.board.flipped is True                    # giliran hitam: papan menghadap hitam
    move(app, chess.E7, chess.E5)
    frames(app, 40)
    assert g.board.flipped is False
    g.undo()
    frames(app, 40)
    assert g.board.flipped is True                    # undo -> giliran hitam lagi
    assert g.players[chess.BLACK].name == "Player 2"


def test_auto_flip_waits_for_animation_then_flips(make_app):
    app = make_app(animation=True)
    g = start_local(app, auto_flip=True)
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    assert g.board.animating and g.board.flipped is False    # tidak memutar papan di tengah animasi
    frames(app, 60)
    assert not g.board.animating and g.board.flipped is True


def test_no_auto_flip_by_default_and_manual_flip_still_works(make_app):
    app = make_app()
    g = start_local(app)
    move(app, chess.E2, chess.E4)
    frames(app, 60)
    assert g.board.flipped is False
    click_btn(app, g.ctrl["flip"])
    assert g.board.flipped is True
    move(app, chess.E7, chess.E5)
    frames(app, 60)
    assert g.board.flipped is True                       # manual tidak ditimpa tanpa auto-flip


def test_auto_flip_does_not_spin_after_checkmate(make_app):
    app = make_app()
    g = start_local(app, auto_flip=True)
    for a, b in [(chess.F2, chess.F3), (chess.E7, chess.E5), (chess.G2, chess.G4), (chess.D8, chess.H4)]:
        move(app, a, b)
        frames(app, 40)
    assert g.game.status.reason == "checkmate"
    before = g.board.flipped
    frames(app, 60)
    assert g.board.flipped == before and g._flip_target is None     # tidak berputar lagi setelah permainan selesai


# ---------------------------------------------------------------------------- Practice Mode
def test_practice_has_no_clock_and_no_resign(make_app):
    app = make_app()
    g = start_practice(app)
    move(app, chess.E2, chess.E4)
    frames(app, 120)
    assert g.clock.snapshot() == (0.0, 0.0)
    assert not g.ctrl["resign"].enabled
    assert g.players[chess.WHITE].name == "White" and g.players[chess.BLACK].subtitle == "Practice"


def test_practice_both_sides_controlled_with_unlimited_undo_redo(make_app):
    app = make_app()
    g = start_practice(app)
    seq = [(chess.E2, chess.E4), (chess.E7, chess.E5), (chess.G1, chess.F3), (chess.B8, chess.C6),
           (chess.F1, chess.B5), (chess.A7, chess.A6)]
    for a, b in seq:
        move(app, a, b)
    assert len(g.game.history) == 6
    for _ in range(6):
        click_btn(app, g.ctrl["undo"])
    assert g.game.board.fen() == chess.STARTING_FEN and not g.ctrl["undo"].enabled
    for _ in range(6):
        click_btn(app, g.ctrl["redo"])
    assert len(g.game.history) == 6 and not g.ctrl["redo"].enabled


def test_practice_san_tooltip_texts(make_app):
    app = make_app()
    g = start_practice(app)
    move(app, chess.E2, chess.E4)
    move(app, chess.D7, chess.D5)
    click_sq(app, chess.E4)
    assert g.board.san_for_target(chess.D5) == "exd5" and g.board.san_for_target(chess.E5) == "e5"
    assert g.board.san_for_target(chess.A1) is None
    g.board.cancel_all()
    g.game.reset("7k/P7/8/8/8/8/8/K7 w - - 0 1")
    g._after_change()
    click_sq(app, chess.A7)
    assert g.board.san_for_target(chess.A8) == "a8=Q+"           # promosi + skak
    g.board.cancel_all()
    g.game.reset("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    g._after_change()
    click_sq(app, chess.E1)
    assert g.board.san_for_target(chess.G1) == "O-O" and g.board.san_for_target(chess.C1) == "O-O-O"


def test_practice_tooltip_renders_and_only_in_practice(make_app):
    app = make_app()
    g = start_practice(app)
    assert g.board.show_san is True
    click_sq(app, chess.G1)
    pos = g.board.square_rect(chess.F3).center
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
    frames(app, 3)
    assert g.board.hover_sq == chess.F3 and g.board.san_for_target(g.board.hover_sq) == "Nf3"
    app.frame(1 / 60)                                              # menggambar tooltip tanpa error
    g2 = start_local(app)
    assert g2.board.show_san is False


def test_practice_shows_legal_move_count_and_check_info(make_app, monkeypatch):
    import ui.game_screen as gsmod
    app = make_app()
    g = start_practice(app)
    texts = []
    real = gsmod.draw_text
    monkeypatch.setattr(gsmod, "draw_text", lambda s, t, *a, **k: (texts.append(t), real(s, t, *a, **k))[1])
    frames(app, 2)
    assert any("20 legal moves" in t for t in texts)
    g.game.reset("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2")
    g._after_change()
    move(app, chess.D8, chess.H4)
    frames(app, 90)
    assert g.game.status.reason == "checkmate" and g.overlay_active
    assert any(t == "Checkmate" for t in texts)


def test_practice_custom_fen_restart_new_game_and_undo_stay_on_fen(make_app):
    app = make_app()
    fen = "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 7"
    g = start_practice(app, fen)
    assert g.game.turn == chess.BLACK
    move(app, chess.A8, chess.A5)
    assert g.game.san_list() == ["Ra5"]
    from core.move_history import format_rows
    assert format_rows(g.game) == [(7, None, "Ra5")]                 # nomor langkah mengikuti FEN
    g.restart()
    assert g.game.board.fen() == fen and g.game.history == []
    move(app, chess.H8, chess.H5)
    g.new_game()
    assert g.game.board.fen() == fen
    move(app, chess.A8, chess.A5)
    g.undo()
    assert g.game.board.fen() == fen


def test_practice_from_finished_position_shows_overlay_and_locks_board(make_app):
    app = make_app()
    g = start_practice(app, "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")        # stalemate
    frames(app, 60)
    assert g.game.status.reason == "stalemate" and g.overlay_active and not g.board.interactive


def test_practice_hint_uses_engine_but_engine_never_plays(make_app):
    eng = FakeEngine()
    app = make_app(eng)
    g = start_practice(app)
    assert g.ctrl["hint"].enabled
    click_btn(app, g.ctrl["hint"])
    frames(app, 5)
    assert g.board.hint is not None
    move(app, chess.E2, chess.E4)
    move(app, chess.E7, chess.E5)                                    # kedua sisi tetap dikendalikan pengguna
    frames(app, 90)
    assert len(g.game.history) == 2 and set(eng.kinds()) <= {"eval", "hint"}


def test_practice_without_engine_disables_hint_gracefully(make_app):
    app = make_app(None)
    g = start_practice(app)
    assert not g.ctrl["hint"].enabled and g.ai is None
