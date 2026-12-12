# ChessMaster AI

Aplikasi catur desktop offline (Python + Pygame + python-chess + Stockfish).

## Status pengembangan
- [x] Tahap 1: struktur proyek, dependency, konfigurasi Pygame, window
- [x] Tahap 2: main menu, navigasi, transisi fade, background animasi, layar Difficulty
- [x] Tahap 3: papan catur interaktif & seluruh aturan (python-chess)
- [x] Tahap 4: animasi perpindahan, capture, check, castling, promosi, dan overlay hasil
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
- Play vs AI, Game History, dan Settings masih layar placeholder sampai tahapnya dibangun.

## Papan catur (Tahap 3)
Menu **Local Multiplayer** membuka layar game (dua pemain, satu komputer).
- Gerakkan bidak dengan klik bidak lalu klik tujuan, atau drag-and-drop. Klik kanan membatalkan pilihan.
- Pion yang sampai baris terakhir membuka modal pilihan Queen/Rook/Bishop/Knight (ESC membatalkan).
- Undo/Redo: tombol, atau `Ctrl+Z` / `Ctrl+Y`. Flip papan: tombol atau `F`. Menu: tombol atau `ESC`.
- New Game, Restart, Resign, dan Menu meminta konfirmasi (klik dua kali) bila ada permainan berjalan.
- Permainan berakhir otomatis pada checkmate, stalemate, insufficient material, threefold repetition,
  dan aturan 50 langkah (otomatis, tanpa klaim). Resign juga mengakhiri permainan.
- Bar evaluasi di kiri papan saat ini berbasis **material**; diganti evaluasi Stockfish di Tahap 5.
- Jam adalah hitung-maju (waktu yang dipakai tiap pemain) dan ikut dikembalikan saat Undo.
- Hint dan Settings dalam game aktif di Tahap 5 dan 7.

## Animasi (Tahap 4)
Semua animasi hanya lapisan visual: status permainan berubah seketika dan sudah tervalidasi sebelum animasi dimulai,
jadi langkah berikutnya, Undo, atau New Game tidak pernah menunggu animasi.
- Perpindahan bidak dengan easing, sedikit terangkat + bayangan (kuda lebih tinggi). Durasi mengikuti jarak.
- Capture: bidak yang dimakan memudar sambil membesar, plus cincin dan percikan di kotak tujuan.
- Castling: raja dan benteng bergerak bersamaan. En passant memudarkan pion yang benar (bukan di kotak tujuan).
- Promosi: modal popup, lalu pion berubah menjadi bidak baru dengan efek pop.
- Check: raja berkedip merah dan memancarkan riak (3 riak saat checkmate).
- Undo/Redo dianimasikan mundur/maju (bidak termakan muncul kembali dengan fade-in).
- Hasil permainan: overlay muncul setelah animasi terakhir selesai, dengan efek blur + fade.
- Matikan semua animasi lewat `"animation": false` di `config/settings.json` (toggle di layar Settings pada Tahap 7).

Aset bidak: lihat `assets/pieces/LICENSES.md` (cburnett GPLv2+, chessnut Apache 2.0).
