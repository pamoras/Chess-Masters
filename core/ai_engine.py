"""Integrasi Stockfish (UCI) lewat python-chess.

- Semua pekerjaan engine berjalan di satu worker thread; UI hanya mengirim permintaan dan membaca hasil
  (poll) sehingga tidak pernah freeze saat AI berpikir.
- Permintaan basi (mis. setelah Undo/New Game) dibatalkan lewat `cancel()` dan hasilnya dibuang.
"""
from __future__ import annotations

import atexit
import logging
import math
import os
import queue
import random
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.engine

from core.constants import BASE_DIR
from core.move_picker import choose_move, clamp_score

log = logging.getLogger(__name__)

MATE_SCORE = 10000
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}   # CREATE_NO_WINDOW di Windows
SKIP_SUFFIXES = {".zip", ".tar", ".gz", ".7z", ".txt", ".md", ".dll", ".nnue", ".pdf", ".html", ".bat", ".py"}


# --------------------------------------------------------------------------- lokasi engine
def _engine_files_in(folder: Path, depth: int = 2) -> list[Path]:
    found: list[Path] = []
    if not folder.is_dir():
        return found
    try:
        for entry in sorted(folder.iterdir()):
            if entry.is_file() and _looks_like_engine(entry):
                found.append(entry)
            elif entry.is_dir() and depth > 0 and "stockfish" in entry.name.lower():
                found.extend(_engine_files_in(entry, depth - 1))
    except OSError:
        pass
    return found


def _looks_like_engine(path: Path) -> bool:
    name = path.name.lower()
    if "stockfish" not in name or path.suffix.lower() in SKIP_SUFFIXES:
        return False
    if os.name == "nt":
        return path.suffix.lower() == ".exe"
    return os.access(path, os.X_OK) or path.suffix == ""


def resolve_engine_path(text: str) -> Path | None:
    """Terima path file ATAU folder (juga yang diapit tanda kutip) dan kembalikan file engine-nya."""
    text = (text or "").strip().strip('"').strip("'").strip()
    if not text:
        return None
    p = Path(text).expanduser()
    if p.is_file():
        return p
    if p.is_dir():
        files = _engine_files_in(p)
        return files[0] if files else None
    return None


_SKIP_DIRS = {"assets", "tests", "core", "ui", "animations", "database", "config", "engine", "stockfish",
              "node_modules", "__pycache__", "venv"}


def _project_engine_dirs() -> list[Path]:
    """engine/ dan stockfish/ di folder proyek, juga engine/ milik subfolder (mis. salinan bersarang)."""
    dirs = [BASE_DIR / "engine", BASE_DIR / "stockfish"]
    try:
        for sub in sorted(BASE_DIR.iterdir()):
            if sub.is_dir() and not sub.name.startswith(".") and sub.name.lower() not in _SKIP_DIRS:
                dirs.append(sub / "engine")
    except OSError:
        pass
    return dirs


def candidate_paths(configured: str = "") -> list[Path]:
    cands: list[Path] = []
    if configured:
        r = resolve_engine_path(configured)
        if r:
            cands.append(r)
    env = os.environ.get("STOCKFISH_PATH")
    if env:
        r = resolve_engine_path(env)
        if r:
            cands.append(r)
    for name in ("stockfish", "stockfish.exe"):
        w = shutil.which(name)
        if w:
            cands.append(Path(w))
    home = Path.home()
    for folder in (*_project_engine_dirs(), BASE_DIR, BASE_DIR.parent,
                   Path("C:/stockfish"), Path("C:/Program Files/Stockfish"),
                   Path("C:/Program Files (x86)/Stockfish"), home / "stockfish", home / "Downloads",
                   Path("/usr/games"), Path("/usr/bin"), Path("/usr/local/bin"), Path("/opt/homebrew/bin")):
        cands.extend(_engine_files_in(folder, depth=2))
    seen, unique = set(), []
    for c in cands:
        if str(c) not in seen:
            seen.add(str(c))
            unique.append(c)
    return unique


def find_stockfish(configured: str = "") -> str | None:
    c = candidate_paths(configured)
    return str(c[0]) if c else None


@dataclass
class EngineCheck:
    ok: bool
    message: str
    name: str = ""


def validate_engine(path: str, timeout: float = 10.0) -> EngineCheck:
    """Jalankan engine sebentar untuk memastikan benar-benar engine UCI. Pesan error dibuat ramah pengguna."""
    resolved = resolve_engine_path(path)
    if resolved is None:
        if path and Path(path.strip().strip('"')).expanduser().is_dir():
            return EngineCheck(False, "Folder itu tidak berisi file stockfish. Pilih file .exe-nya langsung.")
        return EngineCheck(False, "File tidak ditemukan. Periksa kembali path-nya.")
    try:
        eng = chess.engine.SimpleEngine.popen_uci(str(resolved), timeout=timeout, **NO_WINDOW)
    except PermissionError:
        return EngineCheck(False, "Tidak punya izin menjalankan file ini (blokir antivirus/izin file?).")
    except FileNotFoundError:
        return EngineCheck(False, "File tidak ditemukan atau tidak bisa dijalankan.")
    except OSError as exc:
        if getattr(exc, "winerror", None) == 193:
            return EngineCheck(False, "File ini bukan aplikasi Windows yang valid. Pastikan versi 64-bit untuk Windows.")
        return EngineCheck(False, f"Gagal menjalankan file: {exc}")
    except (chess.engine.EngineTerminatedError, chess.engine.EngineError, TimeoutError, asyncio_timeout()) as exc:
        return EngineCheck(False, "File ini tidak merespons sebagai engine UCI. Apakah ini benar stockfish.exe?")
    try:
        name = eng.id.get("name", "UCI engine")
    finally:
        try:
            eng.quit()
        except Exception:
            eng.close()
    return EngineCheck(True, f"Engine siap: {name}", name)


def asyncio_timeout():
    import asyncio
    return asyncio.TimeoutError


# --------------------------------------------------------------------------- request & hasil
@dataclass
class EngineRequest:
    kind: str                  # "move" | "eval" | "hint"
    board: chess.Board
    epoch: int
    token: int
    skill: int = 20
    depth: int | None = None
    movetime: float | None = None
    multipv: int = 1                     # >1: ambil beberapa kandidat lalu pilih dengan pelemahan
    temperature: float | None = None     # None = selalu langkah terbaik
    random_prob: float = 0.0


@dataclass
class EngineResult:
    kind: str
    token: int
    move: chess.Move | None = None
    cp: int | None = None      # sentimeter dari sudut pandang PUTIH
    mate: int | None = None    # >0: putih mengatur mate dalam n; <0: hitam
    depth: int = 0
    error: str | None = None
    loss: int = 0                # kerugian (centipawn) langkah yang dipilih dibanding langkah terbaik
    best_move: chess.Move | None = None

    @property
    def white_fraction(self) -> float:
        """Porsi bar evaluasi untuk putih (0..1), rumus win% ala Lichess."""
        if self.mate is not None:
            return 1.0 if self.mate > 0 else 0.0
        if self.cp is None:
            return 0.5
        return 1.0 / (1.0 + math.exp(-0.00368208 * max(-3000, min(3000, self.cp))))

    @property
    def label(self) -> str:
        if self.mate is not None:
            return f"M{abs(self.mate)}"
        if self.cp is None:
            return ""
        return f"{self.cp / 100:+.1f}" if abs(self.cp) >= 5 else "0.0"


class AIEngine:
    """Satu proses Stockfish + satu worker thread. Aman dipakai dari thread UI."""

    def __init__(self, path: str, seed: int | None = None):
        self.path = path
        self.name = ""
        self.error: str | None = None
        self.ready = threading.Event()
        self._requests: queue.Queue = queue.Queue()
        self._results: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._epoch = 0
        self._token = 0
        self._current = None
        self._engine: chess.engine.SimpleEngine | None = None
        self._crashes = 0
        self._rng = random.Random(seed)
        self._shutdown = False
        self._thread = threading.Thread(target=self._run, name="stockfish-worker", daemon=True)
        self._thread.start()

    # --------------------------------------------------------------- API (thread UI)
    @property
    def dead(self) -> bool:
        return self.error is not None and self.ready.is_set() and not self._thread.is_alive()

    @property
    def starting(self) -> bool:
        return not self.ready.is_set()

    def request(self, kind: str, board: chess.Board, skill: int = 20, depth: int | None = None,
                movetime: float | None = None, multipv: int = 1, temperature: float | None = None,
                random_prob: float = 0.0) -> int:
        with self._lock:
            self._token += 1
            token, epoch = self._token, self._epoch
        self._requests.put(EngineRequest(kind, board.copy(stack=True), epoch, token, skill, depth, movetime,
                                         multipv, temperature, random_prob))
        return token

    def cancel(self) -> None:
        """Batalkan semua permintaan (yang berjalan maupun yang antre). Hasilnya tidak akan pernah muncul di poll()."""
        with self._lock:
            self._epoch += 1
            current = self._current
        if current is not None:
            try:
                current.stop()
            except Exception:
                pass

    def poll(self) -> list[EngineResult]:
        out = []
        while True:
            try:
                out.append(self._results.get_nowait())
            except queue.Empty:
                return out

    def shutdown(self, wait: float = 3.0) -> None:
        self._shutdown = True
        self.cancel()
        self._requests.put(None)
        self._thread.join(timeout=wait)
        eng = self._engine
        if eng is not None and self._thread.is_alive():
            try:
                eng.close()
            except Exception:
                pass

    # ----------------------------------------------------------------- worker thread
    def _start_engine(self) -> None:
        eng = chess.engine.SimpleEngine.popen_uci(self.path, timeout=15, **NO_WINDOW)
        self.name = eng.id.get("name", "Stockfish")
        opts = {}
        if "Threads" in eng.options:
            opts["Threads"] = max(1, min(2, os.cpu_count() or 1))
        if "Hash" in eng.options:
            opts["Hash"] = 64
        if opts:
            eng.configure(opts)
        self._engine = eng

    def _run(self) -> None:
        try:
            self._start_engine()
        except Exception as exc:  # noqa: BLE001
            log.error("Gagal memulai engine: %s", exc)
            self.error = f"Engine gagal dimulai: {exc}"
            self.ready.set()
            return
        self.ready.set()
        while True:
            req = self._requests.get()
            if req is None or self._shutdown:
                break
            if req.epoch != self._epoch:
                continue
            try:
                result = self._process(req)
            except Exception as exc:  # noqa: BLE001
                log.error("Engine error: %s", exc)
                result = EngineResult(req.kind, req.token, error=str(exc) or exc.__class__.__name__)
                self._handle_crash()
            if req.epoch == self._epoch and not self._shutdown:
                self._results.put(result)
        try:
            if self._engine:
                self._engine.quit()
        except Exception:
            try:
                self._engine.close()
            except Exception:
                pass

    def _handle_crash(self) -> None:
        self._crashes += 1
        try:
            if self._engine:
                self._engine.close()
        except Exception:
            pass
        self._engine = None
        if self._crashes <= 2:
            try:
                self._start_engine()   # coba pulihkan sekali dua kali
                return
            except Exception as exc:  # noqa: BLE001
                self.error = f"Engine berhenti dan gagal dimulai ulang: {exc}"
                return
        self.error = "Engine berhenti berulang kali."

    def _process(self, req: EngineRequest) -> EngineResult:
        eng = self._engine
        if eng is None:
            raise chess.engine.EngineTerminatedError("Engine tidak berjalan")
        if "Skill Level" in eng.options:
            eng.configure({"Skill Level": max(0, min(20, req.skill))})
        limit = chess.engine.Limit(depth=req.depth, time=req.movetime)
        legal = list(req.board.legal_moves)
        multipv = max(1, min(req.multipv, len(legal))) if legal else 1
        with eng.analysis(req.board, limit, multipv=multipv) as analysis:
            with self._lock:
                stale = req.epoch != self._epoch
                if not stale:
                    self._current = analysis
            if stale:
                analysis.stop()
            best = analysis.wait()
            info = dict(analysis.info)
            lines = [dict(l) for l in analysis.multipv]
        with self._lock:
            self._current = None
        chosen = best.move
        loss = 0
        if req.kind == "move" and legal and (req.temperature is not None or req.random_prob > 0):
            cands = []
            for line in lines:
                pv, sc = line.get("pv"), line.get("score")
                if pv and sc is not None:
                    cands.append((pv[0], sc.relative.score(mate_score=MATE_SCORE)))
            chosen = choose_move(cands, legal, req.temperature, req.random_prob, self._rng)
            if cands:
                top = clamp_score(max(c for _, c in cands))
                got = next((clamp_score(c) for m, c in cands if m == chosen), None)
                loss = max(0, top - got) if got is not None else 1000     # langkah acak di luar kandidat
        res = EngineResult(req.kind, req.token, move=chosen, depth=int(info.get("depth", 0) or 0), loss=loss,
                           best_move=best.move)
        score = info.get("score")
        if score is not None:
            w = score.white()
            res.mate = w.mate()
            res.cp = None if res.mate is not None else w.score()
        return res


class EngineManager:
    """Memiliki satu AIEngine bersama untuk seluruh aplikasi."""

    def __init__(self, settings):
        self.settings = settings
        self._engine: AIEngine | None = None
        self._path: str | None = None
        atexit.register(self.shutdown)

    def locate(self) -> str | None:
        return find_stockfish(self.settings.get("stockfish_path") or "")

    def get(self) -> AIEngine | None:
        path = self.locate()
        if not path:
            return None
        if self._engine is not None and (self._path != path or self._engine.dead):
            self._engine.shutdown()
            self._engine = None
        if self._engine is None:
            self._engine = AIEngine(path)
            self._path = path
        return self._engine

    def refresh(self) -> None:
        """Panggil setelah path engine diubah: engine lama dihentikan, yang baru dimulai saat dibutuhkan."""
        if self._engine is not None:
            self._engine.shutdown()
        self._engine = None
        self._path = None

    def shutdown(self) -> None:
        self.refresh()


class EngineProbe:
    """Memvalidasi engine di thread terpisah (UI tidak menunggu)."""

    def __init__(self):
        self.state = "idle"       # idle | checking | ok | missing | error
        self.message = ""
        self.name = ""
        self.path = ""
        self._gen = 0

    def start(self, configured: str) -> None:
        self._gen += 1
        gen = self._gen
        self.state, self.message, self.name = "checking", "Memeriksa engine...", ""

        def work():
            path = find_stockfish(configured)
            if not path:
                result = ("missing", "Stockfish tidak ditemukan.", "", "")
            else:
                chk = validate_engine(path)
                result = ("ok" if chk.ok else "error", chk.message, chk.name, path)
            if gen == self._gen:
                self.state, self.message, self.name, self.path = result

        threading.Thread(target=work, daemon=True).start()

    def check_path(self, text: str) -> None:
        """Validasi path yang diketik pengguna."""
        self._gen += 1
        gen = self._gen
        self.state, self.message, self.name = "checking", "Menguji engine...", ""

        def work():
            chk = validate_engine(text)
            if gen == self._gen:
                resolved = resolve_engine_path(text)
                self.state = "ok" if chk.ok else "error"
                self.message, self.name = chk.message, chk.name
                self.path = str(resolved) if resolved else ""

        threading.Thread(target=work, daemon=True).start()
