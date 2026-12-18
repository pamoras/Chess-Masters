"""SoundManager: memuat assets/sounds/*.wav (atau menyintesis bila file tidak ada) dan memutarnya.
Aman dipakai tanpa perangkat audio: semua panggilan menjadi no-op."""
from __future__ import annotations

import logging

import pygame

from audio.synth import SOUND_NAMES, SR, synthesize
from core.constants import ASSETS_DIR

log = logging.getLogger(__name__)


class SoundManager:
    def __init__(self):
        self.enabled = True
        self.volume = 0.8
        self.available = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.played: list[str] = []          # catatan singkat untuk diagnosa/tes

    def init(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.sounds.clear()
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SR, size=-16, channels=1, buffer=512)
            self.available = True
        except pygame.error as exc:
            log.warning("Audio tidak tersedia (%s). Game berjalan tanpa suara.", exc)
            self.available = False
            return
        for name in SOUND_NAMES:
            snd = self._load(name)
            if snd is not None:
                snd.set_volume(self.volume)
                self.sounds[name] = snd

    def _load(self, name: str):
        path = ASSETS_DIR / "sounds" / f"{name}.wav"
        try:
            if path.exists():
                return pygame.mixer.Sound(str(path))
        except pygame.error as exc:
            log.warning("File suara %s rusak (%s); memakai sintesis.", path.name, exc)
        try:
            return pygame.mixer.Sound(buffer=synthesize(name))
        except (pygame.error, TypeError, ValueError) as exc:
            log.warning("Gagal menyiapkan suara %s: %s", name, exc)
            return None

    def set_enabled(self, value: bool) -> None:
        self.enabled = bool(value)

    def play(self, name: str) -> bool:
        """True bila suara benar-benar diputar."""
        if not self.enabled or not self.available:
            return False
        snd = self.sounds.get(name)
        if snd is None:
            return False
        try:
            snd.play()
        except pygame.error:
            return False
        self.played.append(name)
        del self.played[:-50]
        return True


sfx = SoundManager()   # singleton dipakai seluruh aplikasi
