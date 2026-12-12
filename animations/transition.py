"""Transisi fade-out / fade-in antar layar."""
import pygame

from core.constants import Colors


class FadeTransition:
    IDLE, OUT, IN = "idle", "out", "in"

    def __init__(self, duration: float = 0.22):
        self.duration = duration
        self.state = self.IDLE
        self.progress = 0.0
        self._callback = None
        self._overlay: pygame.Surface | None = None

    @property
    def blocking(self) -> bool:
        """True saat fade-out berlangsung: input pengguna diabaikan."""
        return self.state == self.OUT

    @property
    def active(self) -> bool:
        return self.state != self.IDLE

    def start(self, callback) -> None:
        if self.state == self.OUT:
            return
        self._callback = callback
        self.state = self.OUT
        self.progress = 0.0

    def update(self, dt: float) -> None:
        if self.state == self.IDLE:
            return
        self.progress += dt / self.duration
        if self.progress >= 1.0:
            if self.state == self.OUT:
                if self._callback:
                    cb, self._callback = self._callback, None
                    cb()
                self.state = self.IN
                self.progress = 0.0
            else:
                self.state = self.IDLE
                self.progress = 0.0

    def current_alpha(self) -> float:
        if self.state == self.OUT:
            return min(1.0, self.progress)
        if self.state == self.IN:
            return max(0.0, 1.0 - self.progress)
        return 0.0

    def draw(self, surface: pygame.Surface) -> None:
        a = self.current_alpha()
        if a <= 0.0:
            return
        if self._overlay is None or self._overlay.get_size() != surface.get_size():
            self._overlay = pygame.Surface(surface.get_size())
            self._overlay.fill(Colors.BACKGROUND)
        self._overlay.set_alpha(int(255 * a))
        surface.blit(self._overlay, (0, 0))
