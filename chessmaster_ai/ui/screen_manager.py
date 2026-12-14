"""Dasar sistem navigasi layar (dipakai penuh mulai Tahap 2)."""
from __future__ import annotations
import pygame


class Screen:
    """Kelas dasar semua layar."""

    def __init__(self, app):
        self.app = app

    def on_enter(self) -> None: ...
    def on_exit(self) -> None: ...
    def handle_event(self, event: pygame.event.Event) -> None: ...
    def update(self, dt: float) -> None: ...
    def draw(self, surface: pygame.Surface) -> None: ...
    def on_resize(self, size: tuple[int, int]) -> None: ...


class ScreenManager:
    def __init__(self, app):
        self.app = app
        self.screens: dict[str, Screen] = {}
        self.current: Screen | None = None

    def register(self, name: str, screen: Screen) -> None:
        self.screens[name] = screen

    def switch(self, name: str) -> None:
        if self.current:
            self.current.on_exit()
        self.current = self.screens[name]
        self.current.on_enter()

    def handle_event(self, event):
        if self.current:
            self.current.handle_event(event)

    def update(self, dt):
        if self.current:
            self.current.update(dt)

    def draw(self, surface):
        if self.current:
            self.current.draw(surface)

    def on_resize(self, size):
        for s in self.screens.values():
            s.on_resize(size)
