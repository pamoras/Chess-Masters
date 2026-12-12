# ChessMaster AI

Aplikasi catur desktop offline (Python + Pygame + python-chess + Stockfish).

## Status pengembangan
- [x] Tahap 1: struktur proyek, dependency, konfigurasi Pygame, window
- [x] Tahap 2: main menu, navigasi, transisi fade, background animasi, layar Difficulty
- [ ] Tahap 3: papan catur & aturan
- [ ] Tahap 4: animasi
- [ ] Tahap 5: Stockfish AI
- [ ] Tahap 6: Local Multiplayer & Practice
- [ ] Tahap 7: Game History, SQLite, Settings
- [ ] Tahap 8: pengujian & perbaikan

## Instalasi (Windows)
1. Install Python 3.12+ (centang "Add Python to PATH").
2. Buka terminal di folder `chessmaster_ai`, lalu:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Jalankan:
   ```
   python main.py
   ```

## Stockfish (dipakai mulai Tahap 5)
1. Unduh dari https://stockfishchess.org/download/ (versi Windows).
2. Ekstrak, lalu isi `stockfish_path` di `config/settings.json`
   dengan path file `.exe` (gunakan `/` atau `\\`), contoh:
   `"stockfish_path": "C:/tools/stockfish/stockfish-windows-x86-64-avx2.exe"`
   Path ini juga akan bisa diatur dari layar Settings.

## Tes
```
pip install pytest
python -m pytest tests
```

## Kontrol (Tahap 2)
- Mouse: hover/klik tombol. Keyboard di menu: panah atas/bawah + Enter.
- `ESC`: kembali ke menu dari sub-layar. `F11`: fullscreen.
- Difficulty: klik kartu atau panah kiri/kanan; pilihan tersimpan otomatis ke `config/settings.json`.
- Window bisa di-resize (min 1000x640).
- Play vs AI, Local Multiplayer, Game History, dan Settings masih layar placeholder sampai tahapnya dibangun.
