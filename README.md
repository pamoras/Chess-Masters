# ChessMaster AI

Aplikasi catur desktop offline (Python + Pygame + python-chess + Stockfish).

## Status pengembangan
- [x] Tahap 1: struktur proyek, dependency, konfigurasi Pygame, window
- [ ] Tahap 2: main menu & navigasi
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

## Kontrol Tahap 1
`F11` fullscreen, `ESC` keluar, window bisa di-resize (min 1000x640).
