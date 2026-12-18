"""Tes efek suara: sintesis, file aset, SoundManager (termasuk tanpa perangkat audio)."""
import os
import wave
from array import array

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from audio import sound_manager as sm
from audio.synth import SOUND_NAMES, SR, synthesize
from core.constants import ASSETS_DIR

SPEC_SOUNDS = {"move", "capture", "check", "checkmate", "click", "victory", "defeat"}       # sesuai spesifikasi


def samples(pcm):
    a = array("h")
    a.frombytes(pcm)
    return a


def test_all_spec_sounds_exist_as_names():
    assert SPEC_SOUNDS <= set(SOUND_NAMES)


@pytest.mark.parametrize("name", SOUND_NAMES)
def test_synth_is_audible_not_clipped_and_pops_free(name):
    s = samples(synthesize(name))
    ms = len(s) / SR * 1000
    assert 20 <= ms <= 2000, ms
    peak = max(abs(v) for v in s)
    assert 12000 < peak <= 32767                                       # terdengar, tidak clipping
    assert abs(s[-1]) < 300 and abs(s[0]) < 3000                       # ujung dipotong halus (tanpa klik)


def test_durations_make_sense():
    d = {n: len(samples(synthesize(n))) / SR for n in SOUND_NAMES}
    assert d["click"] < 0.06 < d["move"] < 0.2 and d["victory"] > 0.8 and d["defeat"] > 0.8 and d["capture"] > d["move"]


@pytest.mark.parametrize("name", SOUND_NAMES)
def test_shipped_wav_files_valid(name):
    path = ASSETS_DIR / "sounds" / f"{name}.wav"
    assert path.exists(), path
    with wave.open(str(path)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, SR) and w.getnframes() > 100


@pytest.fixture
def mgr():
    pygame.mixer.quit()
    m = sm.SoundManager()
    m.init(True)
    yield m
    pygame.mixer.quit()


def test_manager_loads_and_plays_every_sound(mgr):
    assert mgr.available and set(mgr.sounds) == set(SOUND_NAMES)
    for n in SOUND_NAMES:
        assert mgr.play(n)
    assert mgr.played[-1] == SOUND_NAMES[-1]


def test_disabled_and_unknown_do_not_play(mgr):
    mgr.set_enabled(False)
    assert not mgr.play("move") and mgr.played == []
    mgr.set_enabled(True)
    assert not mgr.play("tidak_ada") and mgr.play("move")


def test_missing_file_falls_back_to_synthesis(monkeypatch, tmp_path):
    pygame.mixer.quit()
    monkeypatch.setattr(sm, "ASSETS_DIR", tmp_path)                    # tidak ada folder sounds
    m = sm.SoundManager()
    m.init(True)
    assert set(m.sounds) == set(SOUND_NAMES) and m.play("capture")
    pygame.mixer.quit()


def test_corrupt_file_falls_back(monkeypatch, tmp_path):
    pygame.mixer.quit()
    (tmp_path / "sounds").mkdir()
    (tmp_path / "sounds" / "move.wav").write_bytes(b"RIFFrusak")
    monkeypatch.setattr(sm, "ASSETS_DIR", tmp_path)
    m = sm.SoundManager()
    m.init(True)
    assert "move" in m.sounds and m.play("move")


def test_no_audio_device_is_silent_noop(monkeypatch):
    pygame.mixer.quit()

    def boom(*a, **k):
        raise pygame.error("no audio device")
    monkeypatch.setattr(pygame.mixer, "init", boom)
    m = sm.SoundManager()
    m.init(True)
    assert not m.available and not m.play("move") and m.sounds == {}


def test_regenerated_files_match_synth(tmp_path):
    with wave.open(str(ASSETS_DIR / "sounds" / "click.wav")) as w:
        assert w.readframes(w.getnframes()) == synthesize("click")     # aset = hasil sintesis terbaru
