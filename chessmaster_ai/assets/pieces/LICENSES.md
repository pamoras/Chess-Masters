# Lisensi aset bidak

Aset diambil dari repositori lichess (https://github.com/lichess-org/lila, folder `public/piece/`).
Daftar lisensi resmi ada di `COPYING.md` repositori tersebut.

| Set        | Pembuat                                   | Lisensi    |
|------------|-------------------------------------------|------------|
| cburnett   | Colin M.L. Burnett                        | GPLv2+     |
| chessnut   | Alexis Luengas                            | Apache 2.0 |

- `_svg/` berisi file sumber SVG, folder `cburnett/` dan `chessnut/` berisi PNG 256x256 hasil render
  (dipakai game agar tidak bergantung pada dukungan SVG di pygame).
- Jika Anda berencana mendistribusikan game ini, pertimbangkan implikasi GPLv2+ pada set cburnett,
  atau gunakan set chessnut (Apache 2.0) yang lebih permisif.
