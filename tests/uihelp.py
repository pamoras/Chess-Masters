"""Fungsi bantu umum untuk tes UI."""
import chess
import pygame

from database.game_repository import GameRepository


def frames(app, n):
    for _ in range(n):
        app.frame(1 / 60)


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


def gs(app):
    return app.screens.screens["game"]


def screen(app, name):
    return app.screens.screens[name]


def cur_name(app):
    return next(k for k, v in app.screens.screens.items() if v is app.screens.current)


def click_sq(app, sq):
    click_pos(app, gs(app).board.square_rect(sq).center)


def move(app, a, b):
    click_sq(app, a)
    click_sq(app, b)


def goto(app, name, n=30):
    app.go_to(name)
    frames(app, n)
    return screen(app, name)


def add_game(repo, mode="local", white="Budi", black="Ani", sans=(), human_color=None, difficulty=None,
             resign=None, fen=None, player_name=None):
    from core.chess_game import ChessGame
    g = ChessGame(fen)
    gid = repo.create(mode, white, black, g.start_fen, player_name=player_name, human_color=human_color,
                      ai_difficulty=difficulty)
    for s in sans:
        g.push(g.board.parse_san(s))
    if resign is not None:
        g.resign(resign)
    if sans or resign is not None:
        repo.save_state(gid, g, 5.0, 3.0)
    return gid
