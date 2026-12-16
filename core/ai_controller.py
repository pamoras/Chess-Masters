"""AIController: logika 'kapan meminta apa' ke engine, tanpa ketergantungan UI.

Alur: setiap posisi berubah -> sync(): batalkan pekerjaan lama, lalu
  - giliran AI  -> minta langkah (skill/depth/waktu sesuai kesulitan)
  - giliran lain -> minta evaluasi posisi (untuk bar evaluasi)
poll() mengembalikan event yang siap dipakai UI. Langkah AI baru dilepas setelah jeda minimum agar terasa
natural, dan hanya bila UI mengizinkan (mis. animasi sebelumnya selesai).
"""
from __future__ import annotations

import chess

from core.chess_game import ChessGame
from core.difficulty import get_level

MIN_THINK = 0.55
EVAL_DEPTH, EVAL_TIME = 14, 0.35
HINT_DEPTH, HINT_TIME = 16, 1.0


class AIController:
    def __init__(self, engine):
        self.engine = engine
        self.t = 0.0
        self.thinking = False
        self.think_token: int | None = None
        self.think_started = 0.0
        self.pending_move: chess.Move | None = None
        self.eval_token: int | None = None
        self.eval = None                      # EngineResult terakhir (sudut pandang putih)
        self.hint_token: int | None = None
        self.hint_pending = False
        self.error: str | None = None
        self._error_reported = False
        self.last_request: dict | None = None  # untuk diagnosa/tes

    # ------------------------------------------------------------------ status
    @property
    def starting(self) -> bool:
        return not self.engine.ready.is_set()

    def tick(self, dt: float) -> None:
        self.t += dt

    def reset(self) -> None:
        self.eval = None

    # --------------------------------------------------------------- permintaan
    def sync(self, game: ChessGame, ai_color: bool | None, difficulty: str) -> None:
        """Dipanggil setiap kali posisi berubah (langkah, undo/redo, game baru, resign)."""
        self.engine.cancel()
        self.thinking = False
        self.pending_move = None
        self.hint_pending = False
        self.think_token = self.eval_token = self.hint_token = None
        if game.is_over:
            return
        if ai_color is not None and game.turn == ai_color:
            lv = get_level(difficulty)
            self.last_request = {"kind": "move", "skill": lv["skill_level"], "depth": lv["depth"],
                                 "movetime": lv["movetime"], "multipv": lv.get("multipv", 1),
                                 "temperature": lv.get("temperature"), "random_prob": lv.get("random_prob", 0.0)}
            self.think_token = self.engine.request(
                "move", game.board, skill=lv["skill_level"], depth=lv["depth"], movetime=lv["movetime"],
                multipv=lv.get("multipv", 1), temperature=lv.get("temperature"),
                random_prob=lv.get("random_prob", 0.0))
            self.thinking = True
            self.think_started = self.t
        else:
            self.last_request = {"kind": "eval"}
            self.eval_token = self.engine.request("eval", game.board, skill=20, depth=EVAL_DEPTH, movetime=EVAL_TIME)

    def request_hint(self, game: ChessGame) -> None:
        if game.is_over or self.hint_pending:
            return
        self.hint_pending = True
        self.last_request = {"kind": "hint"}
        self.hint_token = self.engine.request("hint", game.board, skill=20, depth=HINT_DEPTH, movetime=HINT_TIME)

    # -------------------------------------------------------------------- hasil
    def poll(self, can_release: bool = True) -> list[tuple[str, object]]:
        events: list[tuple[str, object]] = []
        for res in self.engine.poll():
            if res.error:
                self.error = res.error
                continue
            if res.kind == "move" and res.token == self.think_token:
                self.eval = res                       # skor posisi sebelum langkah AI
                self.pending_move = res.move
            elif res.kind == "eval" and res.token == self.eval_token:
                self.eval = res
            elif res.kind == "hint" and res.token == self.hint_token:
                self.hint_pending = False
                if res.move is not None:
                    events.append(("hint", res.move))
        if self.engine.ready.is_set() and self.engine.error and not self.error:
            self.error = self.engine.error
        if self.error and not self._error_reported:
            self._error_reported = True
            events.append(("error", self.error))
        if (self.pending_move is not None and can_release and self.t - self.think_started >= MIN_THINK):
            move, self.pending_move, self.thinking = self.pending_move, None, False
            events.append(("ai_move", move))
        return events
