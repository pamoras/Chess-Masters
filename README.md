# ChessMaster AI

Aplikasi catur desktop offline (Python + Pygame + python-chess + Stockfish).

## Status pengembangan
- [x] Tahap 1: struktur proyek, dependency, konfigurasi Pygame, window
- [x] Tahap 2: main menu, navigasi, transisi fade, background animasi, layar Difficulty
- [x] Tahap 3: papan catur interaktif & seluruh aturan (python-chess)
- [x] Tahap 4: animasi perpindahan, capture, check, castling, promosi, dan overlay hasil
- [x] Tahap 5: Stockfish AI, 4 tingkat kesulitan, thinking indicator, evaluasi & hint
- [x] Tahap 6: Local Multiplayer & Practice Mode
- [x] Tahap 7: Game History (SQLite), Settings lengkap, efek suara
- [ ] Tahap 8: pengujian & perbaikan

## Instalasi (Windows)
1. Install Python 3.12+ (centang "Add Python to PATH").
2. Buka terminal di folder proyek (yang berisi `main.py`), lalu:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   Catatan: proyek memakai **pygame-ce** (cocok untuk Python 3.14). Jika venv Anda sudah berisi pygame-ce,
   python-chess, dan Pillow, tidak perlu menginstal ulang. Update antar-tahap tidak menambah dependency baru.
3. Jalankan:
   ```
   python main.py
   ```
   Pastikan pojok kiri bawah menu utama menampilkan versi terbaru (mis. `v0.6.0 · Tahap 6`).
   Jangan mengekstrak zip tahap berikutnya ke *dalam* folder proyek; timpa file di folder proyek yang sama.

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

## Papan catur (Tahap 3)
Menu **Local Multiplayer** membuka layar *Local Games* dengan dua mode (lihat bagian Local & Practice di bawah).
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

## Game History, Settings, dan Suara (Tahap 7)
**Penyimpanan otomatis.** Setiap permainan (vs AI, Local, Practice) disimpan ke SQLite (`data/chessmaster.db`, dibuat otomatis)
setelah *setiap* langkah, undo/redo, atau resign. Yang tersimpan: mode, nama pemain, tingkat kesulitan AI, hasil, waktu mulai dan
selesai, daftar langkah (UCI + SAN), PGN, FEN akhir, dan waktu jam. Permainan tanpa langkah tidak disimpan. Jika database rusak,
file lama diamankan sebagai `chessmaster.db.corrupt-<waktu>` dan database baru dibuat; jika tidak bisa dibuka sama sekali, game
tetap jalan tanpa riwayat.

**Game History** (menu utama): daftar terbaru dulu, filter All / vs AI / Local / Practice, cari nama pemain, pratinjau papan,
statistik menang/kalah/seri melawan AI.
- **Review**: putar ulang langkah demi langkah (tombol `|< < > >|`, panah kiri/kanan, `Home`/`End`, klik langkah di daftar,
  `Space` untuk autoplay, `F` flip). Dianimasikan bila Animations aktif.
- **Continue Game**: melanjutkan permainan yang belum selesai pada baris yang sama (nama, warna, level AI, jam, dan posisi
  awal FEN ikut dipulihkan).
- **Export PGN**: menulis file ke folder `exports/`. **Delete** dan **Clear All** meminta konfirmasi (klik dua kali).

**Settings** (menu utama, atau tombol Settings di dalam permainan lalu kembali ke permainan yang sama): Player name, AI difficulty,
Board orientation, Animations, Auto-flip, Board theme (Classic/Midnight/Walnut), Piece theme (Classic/Modern), Fullscreen,
Resolution, Sound, lokasi Stockfish, hapus riwayat, dan reset ke default. Semua langsung diterapkan dan disimpan ke
`config/settings.json`.

**Efek suara**: langkah, capture, rokade, promosi, check, checkmate, klik tombol, kemenangan, kekalahan, seri, dan langkah ilegal.
Suara dibuat dengan sintesis (tanpa file dari luar) dan disimpan di `assets/sounds/*.wav`; Anda boleh mengganti file mana pun
dengan suara sendiri (WAV 16-bit), atau membuat ulang semuanya dengan `python tools/generate_sounds.py`. Tanpa perangkat audio,
game berjalan tanpa suara.

Saran `.gitignore`: `data/`, `exports/`, `engine/*.exe`, `__pycache__/`, `.venv/`.

## Local Multiplayer & Practice Mode (Tahap 6)
Menu **Local Multiplayer** membuka layar setup dengan dua mode:
- **Two Players**: Player 1 = White, Player 2 = Black di satu komputer. Nama bisa diisi (maks. 16 karakter, `Tab`
  pindah kolom, `Enter` mulai) dan tersimpan. **Auto-flip board** memutar papan menghadap pemain yang sedang giliran
  (setelah animasi selesai, dan tidak berputar lagi setelah permainan berakhir). Flip manual tetap tersedia.
- **Practice Mode**: latihan bebas, kedua sisi Anda yang gerakkan.
  - Langkah legal selalu ditandai. Arahkan kursor ke kotak tujuan untuk melihat **notasi SAN**-nya (mis. `Nf3`, `exd5+`, `a8=Q`, `O-O`).
  - Undo/Redo tanpa batas, Restart/New Game kembali ke posisi awal yang Anda pilih. Tidak ada jam dan tidak ada Resign.
  - Info skak/skakmat jelas, plus jumlah langkah legal. Hint dan bar evaluasi aktif bila Stockfish terpasang
    (engine tidak pernah melangkah di mode ini).
  - **Posisi awal (FEN)** opsional: tempel FEN untuk berlatih dari posisi tertentu (mis. skakmat dalam satu langkah).
    FEN divalidasi: format salah, raja kurang/lebih, pion di baris pertama/terakhir, atau lawan sedang diskak akan ditolak
    dengan pesan yang jelas. FEN yang hanya berisi penempatan bidak dilengkapi otomatis.

## Play vs AI (Tahap 5)
- **Play vs AI** membuka layar setup: pilih warna (White/Black/Random), tingkat kesulitan, dan lihat status Stockfish.
  Jika engine tidak ditemukan, game menampilkan pesan yang jelas dan tombol **Configure Engine**.
- **Tingkat kesulitan** (lihat `core/difficulty.py`) mengatur Skill Level, depth, dan waktu analisis, ditambah pelemahan
  sendiri untuk level bawah: Stockfish standar tidak bisa lebih lemah dari Skill Level 0 (sudah ~1400 rating), terlalu
  kuat untuk pemula. Beginner dan Intermediate meminta beberapa langkah kandidat (MultiPV) lalu memilih secara acak
  berbobot (`temperature`), dan Beginner kadang memainkan langkah ceroboh (`random_prob`).

  | Level | Perkiraan kekuatan | Cara kerja |
  |---|---|---|
  | Beginner | ~600 | depth 1, 8 kandidat, banyak salah langkah, 10% langkah acak |
  | Intermediate | ~1100 | depth 3, 6 kandidat, noise sedang |
  | Advanced | ~1800 | Skill Level 5, depth 5 |
  | Expert | ~3000+ | kekuatan penuh, depth 18, 3 detik |

  Angka kekuatan adalah **perkiraan kasar** (skala mirip rating Lichess), hasil pengukuran rata-rata kerugian per langkah
  terhadap analisis Stockfish dengan level Lichess sebagai patokan, lalu dicek lewat pertandingan antar level.
  Jika terasa terlalu mudah/sulit, ubah `temperature`, `random_prob`, atau `depth` di file itu.
- Stockfish berjalan di thread terpisah, jadi UI tetap responsif saat AI berpikir. Ada indikator "Thinking...".
  Langkah AI baru dimainkan setelah jeda singkat dan setelah animasi sebelumnya selesai.
- **Undo** di mode AI mengembalikan satu giliran penuh (langkah Anda + balasan AI). Undo saat AI berpikir
  membatalkan pencariannya. **Redo** memutar ulang keduanya.
- **Hint** menampilkan panah langkah terbaik (analisis kekuatan penuh), aktif pada giliran Anda.
- **Bar evaluasi** memakai skor Stockfish (label `+0.3`, `-1.2`, atau `M3` untuk mate). Tanpa engine, bar kembali
  ke evaluasi material. Di Local Multiplayer, engine (bila ada) hanya dipakai untuk evaluasi dan hint.
- Resign di mode AI berarti Anda yang menyerah.

Aset bidak: lihat `assets/pieces/LICENSES.md` (cburnett GPLv2+, chessnut Apache 2.0).
