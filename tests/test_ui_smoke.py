"""Smoke test UI Tahap 2 memakai driver SDL dummy (tanpa window nyata)."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

import core.settings_manager as sm


@pytest.fixture
def app(tmp_path, monkeypatch):
    # jangan menimpa settings.json asli saat tes
    monkeypatch.setattr(sm, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))
    from main import App
    from ui.components import clear_caches
    clear_caches()
    a = App()
    a.engines.get = lambda: None   # tes non-AI tidak boleh menyalakan Stockfish
    yield a
    pygame.quit()
    clear_caches()


def run(app, seconds=0.6):
    for _ in range(int(seconds * 60)):
        app.frame(1 / 60)


def click(app, pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
    app.frame(1 / 60)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
    app.frame(1 / 60)


def current(app):
    return app.screens.current


def test_menu_starts_and_renders(app):
    run(app, 1.0)
    assert current(app) is app.screens.screens["main_menu"]


def test_navigation_to_every_screen_and_back(app):
    menu = app.screens.screens["main_menu"]
    for idx, name in enumerate(["play_setup", "local_setup", "difficulty", "history", "settings"]):
        run(app, 0.3)
        click(app, menu.buttons[idx].rect.center)
        run(app, 0.6)
        assert current(app) is app.screens.screens[name], name
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0))
        run(app, 0.6)
        assert current(app) is menu, f"kembali dari {name}"


def test_keyboard_navigation(app):
    menu = app.screens.screens["main_menu"]
    run(app, 0.5)
    for _ in range(3):  # fokus ke tombol ke-3 (Difficulty)
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode="", scancode=0))
        app.frame(1 / 60)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", scancode=0))
    run(app, 0.6)
    assert current(app) is app.screens.screens["difficulty"]


def test_difficulty_selection_is_persisted(app):
    app.go_to("difficulty")
    run(app, 0.8)
    screen = current(app)
    click(app, screen.rects["expert"].center)
    assert app.settings.get("ai_difficulty") == "expert"
    click(app, screen.rects["beginner"].center)
    assert app.settings.get("ai_difficulty") == "beginner"


def test_input_blocked_during_fade_out(app):
    menu = app.screens.screens["main_menu"]
    run(app, 0.5)
    app.go_to("difficulty")
    app.frame(1 / 60)  # fade-out mulai
    click(app, menu.buttons[4].rect.center)  # klik Settings saat transisi -> diabaikan
    run(app, 0.6)
    assert current(app) is app.screens.screens["difficulty"]


def test_exit_button_quits(app):
    menu = app.screens.screens["main_menu"]
    run(app, 0.5)
    click(app, menu.buttons[5].rect.center)
    run(app, 0.6)
    assert app.running is False


def test_resize_and_animation_off(app):
    run(app, 0.3)
    pygame.event.post(pygame.event.Event(pygame.VIDEORESIZE, w=1000, h=640, size=(1000, 640)))
    run(app, 0.3)
    assert app.screen.get_size() == (1000, 640)
    app.settings.set("animation", False)
    app.go_to("difficulty")
    assert current(app) is app.screens.screens["difficulty"]  # langsung, tanpa fade
