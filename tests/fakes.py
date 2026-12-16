"""Engine palsu deterministik untuk menguji logika UI/AI tanpa Stockfish."""
import threading

import chess

from core.ai_engine import EngineResult


def first_legal(board: chess.Board):
    return sorted(board.legal_moves, key=lambda m: m.uci())[0]


class FakeEngine:
    def __init__(self, picker=first_legal, hold=False, cp=25):
        self.name = "FakeFish 1.0"
        self.error = None
        self.ready = threading.Event()
        self.ready.set()
        self.picker, self.hold, self.cp = picker, hold, cp
        self.requests: list[dict] = []
        self._out: list[EngineResult] = []
        self._held: list[EngineResult] = []
        self._token = 0
        self.cancels = 0
        self.inject_error: str | None = None

    def request(self, kind, board, skill=20, depth=None, movetime=None, multipv=1, temperature=None,
                random_prob=0.0):
        self._token += 1
        self.requests.append({"kind": kind, "fen": board.fen(), "skill": skill, "depth": depth,
                              "movetime": movetime, "multipv": multipv, "temperature": temperature,
                              "random_prob": random_prob, "token": self._token})
        if self.inject_error:
            res = EngineResult(kind, self._token, error=self.inject_error)
        else:
            move = self.picker(board) if kind in ("move", "hint") else None
            res = EngineResult(kind, self._token, move=move, cp=self.cp, depth=7)
        (self._held if self.hold else self._out).append(res)
        return self._token

    def release(self):
        self._out += self._held
        self._held = []

    def cancel(self):
        self.cancels += 1
        self._out.clear()
        self._held.clear()

    def poll(self):
        out, self._out = self._out, []
        return out

    def shutdown(self, wait=3.0):
        pass

    def kinds(self):
        return [r["kind"] for r in self.requests]


class FakeManager:
    def __init__(self, engine=None):
        self.engine = engine

    def get(self):
        return self.engine

    def locate(self):
        return "/fake/stockfish" if self.engine else None

    def refresh(self):
        self.refreshed = True

    def shutdown(self):
        pass
