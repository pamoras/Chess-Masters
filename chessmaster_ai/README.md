# ChessMaster AI

Aplikasi catur desktop offline (Python + Pygame + python-chess + Stockfish).

## Status pengembangan
- [x] Tahap 1: struktur proyek, dependency, konfigurasi Pygame, window
- [x] Tahap 2: main menu, navigasi, transisi fade, background animasi, layar Difficulty
- [x] Tahap 3: papan catur interaktif & seluruh aturan (python-chess)
- [x] Tahap 4: animasi perpindahan, capture, check, castling, promosi, dan overlay hasil
- [x] Tahap 5: Stockfish AI, 4 tingkat kesulitan, thinking indicator, evaluasi & hint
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

## Stockfish
1. Unduh dari https://stockfishchess.org/download/ (versi Windows).
2. Ekstrak arsipnya. Pilih salah satu cara agar game menemukan engine:
   - **Otomatis:** salin file `.exe` (atau seluruh folder hasil ekstrak) ke folder `engine/` di samping `main.py`.
     Lokasi umum seperti `C:\stockfish`, `C:\Program Files\Stockfish`, dan PATH juga dicari otomatis.
   - **Lewat game:** Play vs AI > **Configure Engine**, lalu ketik/paste path, klik **Browse...**,
     atau **drag & drop** file `.exe` ke jendela game. Tombol **Test** memeriksa file, **Save** menyimpannya
     ke `config/settings.json` (`stockfish_path`).
   - **Manual:** isi `"stockfish_path"` di `config/settings.json`, contoh
     `"C:/tools/stockfish/stockfish-windows-x86-64-avx2.exe"`. Variabel lingkungan `STOCKFISH_PATH` juga dipakai.
   Pilih build yang sesuai CPU: `avx2` untuk kebanyakan PC modern, `x86-64` bila ragu (paling kompatibel).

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
- Game History dan Settings masih layar placeholder sampai tahapnya dibangun.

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

## Play vs AI (Tahap 5)
- **Play vs AI** membuka layar setup: pilih warna (White/Black/Random), tingkat kesulitan, dan lihat status Stockfish.
  Jika engine tidak ditemukan, game menampilkan pesan yang jelas dan tombol **Configure Engine**.
- Kesulitan mengatur tiga parameter Stockfish sekaligus: *Skill Level*, batas *depth*, dan batas *waktu* per langkah
  (lihat `core/difficulty.py`).
- Stockfish berjalan di thread terpisah, jadi UI tetap responsif saat AI berpikir. Ada indikator "Thinking...".
  Langkah AI baru dimainkan setelah jeda singkat dan setelah animasi sebelumnya selesai.
- **Undo** di mode AI mengembalikan satu giliran penuh (langkah Anda + balasan AI). Undo saat AI berpikir
  membatalkan pencariannya. **Redo** memutar ulang keduanya.
- **Hint** menampilkan panah langkah terbaik (analisis kekuatan penuh), aktif pada giliran Anda.
- **Bar evaluasi** memakai skor Stockfish (label `+0.3`, `-1.2`, atau `M3` untuk mate). Tanpa engine, bar kembali
  ke evaluasi material. Di Local Multiplayer, engine (bila ada) hanya dipakai untuk evaluasi dan hint.
- Resign di mode AI berarti Anda yang menyerah.

Aset bidak: lihat `assets/pieces/LICENSES.md` (cburnett GPLv2+, chessnut Apache 2.0).
