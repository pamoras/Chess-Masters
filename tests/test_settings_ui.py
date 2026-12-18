"""Tes layar Settings: setiap kontrol harus (1) berubah di UI, (2) tersimpan permanen, (3) benar-benar diterapkan."""
import json

import chess
import pygame

from audio.sound_manager import sfx
from core.constants import BOARD_THEMES
from core.game_state import GameMode
from core.settings_manager import DEFAULTS, SettingsManager
from tests.uihelp import (add_game, click_btn, click_pos, cur_name, frames, goto, gs, key, move, screen, typed)


def on_disk(app):
    return json.loads(app.settings.path.read_text(encoding="utf-8"))


def open_tab(app, st, i):
    click_pos(app, st.tab_rects[i].center)
    frames(app, 3)


def click_hit(app, st, key_, value):
    rect = dict((v, r) for r, v in st.hit[key_])[value]
    click_pos(app, rect.center)


def open_settings(app, origin="main_menu"):
    app.open_settings(origin)
    frames(app, 30)
    return screen(app, "settings")


def test_all_tabs_render_and_switch(ui_app):
    app = ui_app()
    st = open_settings(app)
    for i in range(3):
        open_tab(app, st, i)
        assert st.tab == i
        frames(app, 3)


def test_gameplay_controls_are_saved_and_persist_across_restart(ui_app):
    app = ui_app(animation=True)
    st = open_settings(app)
    frames(app, 2)
    click_hit(app, st, "difficulty", "advanced")
    click_hit(app, st, "orientation", "black")
    assert app.settings.get("ai_difficulty") == "advanced" and app.settings.get("board_orientation") == "black"
    click_pos(app, st.tg_anim.rect.center)
    click_pos(app, st.tg_flip.rect.center)
    assert app.settings.get("animation") is False and app.settings.get("auto_flip") is True
    saved = on_disk(app)                                            # tertulis ke file, bukan hanya di memori
    assert saved["ai_difficulty"] == "advanced" and saved["board_orientation"] == "black"
    assert saved["animation"] is False and saved["auto_flip"] is True
    again = SettingsManager(app.settings.path)                      # simulasi menjalankan ulang aplikasi
    assert again.get("ai_difficulty") == "advanced" and again.get("animation") is False


def test_orientation_applies_to_next_local_game(ui_app):
    app = ui_app()
    st = open_settings(app)
    click_hit(app, st, "orientation", "black")
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    assert gs(app).board.flipped is True


def test_difficulty_applies_to_next_ai_game(ui_app):
    from tests.fakes import FakeEngine
    eng = FakeEngine()
    app = ui_app(eng)
    st = open_settings(app)
    click_hit(app, st, "difficulty", "beginner")
    app.start_game(GameMode.AI, side="black")
    frames(app, 40)
    assert gs(app).difficulty == "beginner" and [r for r in eng.requests if r["kind"] == "move"][0]["depth"] == 1


def test_player_name_commit_rules(ui_app):
    app = ui_app()
    st = open_settings(app)
    click_pos(app, st.name.rect.center)
    key(app, pygame.K_a, pygame.KMOD_CTRL)
    typed(app, "Budi Santoso yang sangat panjang sekali")
    assert len(st.name.text) == 16
    key(app, pygame.K_RETURN)
    assert app.settings.get("player_name") == "Budi Santoso yang"[:16].strip() and not st.name.focused
    click_pos(app, st.name.rect.center)
    key(app, pygame.K_a, pygame.KMOD_CTRL)
    key(app, pygame.K_BACKSPACE)
    key(app, pygame.K_ESCAPE)                                       # ESC saat mengetik = simpan, bukan keluar
    assert app.settings.get("player_name") == "Player" and cur_name(app) == "settings"
    click_pos(app, st.name.rect.center)
    typed(app, "Ani")
    click_pos(app, st.tab_rects[1].center)                          # klik di luar kolom = simpan
    assert app.settings.get("player_name") == "PlayerAni"             # klik di luar/pindah tab menyimpan, bukan membuang


def test_board_and_piece_theme_apply_live_to_the_game_board(ui_app):
    app = ui_app()
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    g = gs(app)
    assert g.board.theme == BOARD_THEMES["classic"] and g.board.pieces.theme == "cburnett"
    g.open_settings()
    frames(app, 30)
    st = screen(app, "settings")
    open_tab(app, st, 1)
    frames(app, 2)
    click_hit(app, st, "board_theme", "walnut")
    click_hit(app, st, "piece_theme", "chessnut")
    assert app.settings.get("board_theme") == "walnut" and app.settings.get("piece_theme") == "chessnut"
    assert g.board.theme == BOARD_THEMES["walnut"] and g.board.pieces.theme == "chessnut" and g.board._surf_cache == {}
    key(app, pygame.K_ESCAPE)                                       # kembali ke permainan yang sama
    frames(app, 30)
    assert cur_name(app) == "game" and g.game.san_list() == ["e4"] and g.record_id is not None
    app.frame(1 / 60)
    assert on_disk(app)["board_theme"] == "walnut"


def test_in_game_settings_button_returns_to_game_and_menu_origin_returns_to_menu(ui_app):
    app = ui_app()
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    assert gs(app).ctrl["settings"].enabled
    click_btn(app, gs(app).ctrl["settings"])
    frames(app, 30)
    assert cur_name(app) == "settings" and screen(app, "settings").origin == "game"
    click_btn(app, screen(app, "settings").btn_back)
    frames(app, 30)
    assert cur_name(app) == "game" and gs(app).game.san_list() == ["e4"]
    gs(app)._to_menu()
    frames(app, 30)
    st = open_settings(app, "main_menu")
    key(app, pygame.K_ESCAPE)
    frames(app, 30)
    assert cur_name(app) == "main_menu"


def test_sound_toggle_controls_the_real_sound_manager(ui_app):
    app = ui_app()
    st = open_settings(app)
    open_tab(app, st, 2)
    frames(app, 2)
    assert app.settings.get("sound") is True and sfx.enabled is True
    sfx.played.clear()
    click_btn(app, st.btn_test)
    assert "capture" in sfx.played                                   # tombol Test memutar suara
    click_pos(app, st.tg_sound.rect.center)
    assert app.settings.get("sound") is False and sfx.enabled is False and on_disk(app)["sound"] is False
    sfx.played.clear()
    click_btn(app, st.btn_test)
    assert sfx.played == []                                          # dimatikan -> senyap
    click_pos(app, st.tg_sound.rect.center)
    assert sfx.enabled is True


def test_animation_toggle_stops_board_animations(ui_app):
    app = ui_app(animation=True)
    app.start_game(GameMode.LOCAL)
    frames(app, 30)
    move(app, chess.E2, chess.E4)
    assert gs(app).board.animating
    frames(app, 60)
    app.settings.set("animation", False)
    app.apply_settings()
    move(app, chess.E7, chess.E5)
    assert not gs(app).board.animating


def test_fullscreen_and_resolution_controls(ui_app):
    app = ui_app()
    st = open_settings(app)
    open_tab(app, st, 1)
    frames(app, 2)
    sizes = app.available_resolutions()
    assert (1000, 640) in sizes and all(isinstance(s, tuple) for s in sizes)
    app.set_resolution(1000, 640)
    frames(app, 2)
    assert app.screen.get_size() == (1000, 640) and app.settings.get("resolution") == [1000, 640]
    click_btn(app, st.btn_res_next)
    frames(app, 3)
    if len(sizes) > 1:
        assert tuple(app.settings.get("resolution")) == sizes[1] and app.screen.get_size() == sizes[1]
    click_btn(app, st.btn_res_prev)
    assert tuple(app.settings.get("resolution")) == sizes[0]
    click_btn(app, st.btn_res_prev)                                  # batas bawah: tidak error / tidak lewat
    assert tuple(app.settings.get("resolution")) == sizes[0]
    click_pos(app, st.tg_full.rect.center)
    frames(app, 3)
    assert app.settings.get("fullscreen") is True and on_disk(app)["fullscreen"] is True
    assert not st.btn_res_next.enabled                               # resolusi dikunci saat fullscreen
    click_pos(app, st.tg_full.rect.center)
    frames(app, 3)
    assert app.settings.get("fullscreen") is False and tuple(app.settings.get("resolution")) == sizes[0]
    # ukuran jendela yang tersimpan tidak tertimpa event resize basi dari mode fullscreen
    key(app, pygame.K_F11)                                           # F11 tetap sinkron dengan toggle
    frames(app, 3)
    assert app.settings.get("fullscreen") is True and st.tg_full.value is True


def test_reset_defaults_needs_confirm_and_keeps_engine_path(ui_app):
    app = ui_app()
    st = open_settings(app)
    app.settings.set("stockfish_path", "/opt/sf/stockfish")
    click_hit(app, st, "difficulty", "expert")
    app.settings.set("sound", False)
    app.apply_settings()
    click_btn(app, st.btn_reset)
    assert app.settings.get("ai_difficulty") == "expert"             # klik pertama hanya minta konfirmasi
    click_btn(app, st.btn_reset)
    assert app.settings.get("ai_difficulty") == DEFAULTS["ai_difficulty"] and app.settings.get("sound") is True
    assert app.settings.get("stockfish_path") == "/opt/sf/stockfish" and sfx.enabled is True
    assert on_disk(app)["ai_difficulty"] == DEFAULTS["ai_difficulty"]


def test_engine_button_roundtrip_and_clear_history(ui_app):
    app = ui_app()
    add_game(app.repo, "local", "A", "B", ["e4"])
    st = open_settings(app)
    open_tab(app, st, 2)
    frames(app, 2)
    click_btn(app, st.btn_clear)
    assert app.repo.count() == 1
    click_btn(app, st.btn_clear)
    assert app.repo.count() == 0
    click_btn(app, st.btn_engine)
    frames(app, 30)
    assert cur_name(app) == "engine_setup" and screen(app, "engine_setup").return_to == "settings"
    key(app, pygame.K_ESCAPE)
    frames(app, 30)
    assert cur_name(app) == "settings" and st.origin == "main_menu"
