"""Membuat ulang file WAV di assets/sounds dari sintesis (python tools/generate_sounds.py).
Anda bebas mengganti file .wav mana pun dengan suara sendiri (mono/stereo 16-bit); game akan memakainya."""
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from audio.synth import SOUND_NAMES, SR, synthesize  # noqa: E402


def main() -> None:
    out = ROOT / "assets" / "sounds"
    out.mkdir(parents=True, exist_ok=True)
    for name in SOUND_NAMES:
        pcm = synthesize(name)
        with wave.open(str(out / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm)
        print(f"{name}.wav  {len(pcm) / 2 / SR * 1000:.0f} ms")


if __name__ == "__main__":
    main()
