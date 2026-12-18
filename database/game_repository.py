"""GameRepository: simpan/baca permainan (moves, PGN, FEN akhir, hasil) di SQLite."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import chess

from core.chess_game import ChessGame
from database.db import Database

MODE_LABELS = {"ai": "vs AI", "local": "Local", "practice": "Practice"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def local_dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone()


@dataclass
class GameRecord:
    id: int
    mode: str
    white_name: str
    black_name: str
    player_name: str | None
    human_color: str | None
    ai_difficulty: str | None
    result: str
    termination: str
    start_fen: str
    start_time: str
    end_time: str | None
    updated_time: str
    move_count: int
    moves_uci: list[str] = field(default_factory=list)
    moves_san: list[str] = field(default_factory=list)
    pgn: str = ""
    final_fen: str = ""
    white_secs: float = 0.0
    black_secs: float = 0.0

    @property
    def finished(self) -> bool:
        return self.termination != "in_progress"

    @property
    def mode_label(self) -> str:
        return MODE_LABELS.get(self.mode, self.mode)

    def outcome_for_human(self) -> str | None:
        """'win' | 'loss' | 'draw' untuk mode AI; None bila belum selesai atau bukan mode AI."""
        if self.mode != "ai" or not self.finished or self.human_color not in ("white", "black"):
            return None
        if self.result == "1/2-1/2":
            return "draw"
        white_won = self.result == "1-0"
        return "win" if white_won == (self.human_color == "white") else "loss"


def pgn_headers(mode: str, start_time: str, difficulty_label: str | None = None) -> dict[str, str]:
    h = {"Event": f"ChessMaster AI - {MODE_LABELS.get(mode, mode)}", "Site": "ChessMaster AI",
         "Date": local_dt(start_time).strftime("%Y.%m.%d"), "Round": "-"}
    if difficulty_label:
        h["AIDifficulty"] = difficulty_label
    return h


class GameRepository:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------------ tulis
    def create(self, mode: str, white: str, black: str, start_fen: str, player_name: str | None = None,
               human_color: str | None = None, ai_difficulty: str | None = None) -> int:
        now = now_iso()
        cur = self.db.execute(
            "INSERT INTO games (mode, white_name, black_name, player_name, human_color, ai_difficulty, start_fen,"
            " start_time, updated_time, final_fen) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (mode, white, black, player_name, human_color, ai_difficulty, start_fen, now, now, start_fen))
        return int(cur.lastrowid)

    def save_state(self, game_id: int, game: ChessGame, white_secs: float = 0.0, black_secs: float = 0.0,
                   difficulty_label: str | None = None) -> None:
        """Perbarui langkah, PGN, FEN akhir, hasil, dan waktu. end_time dikosongkan bila permainan dibuka kembali (undo)."""
        row = self.db.query("SELECT mode, white_name, black_name, start_time, end_time FROM games WHERE id=?", (game_id,))
        if not row:
            raise KeyError(f"Game {game_id} tidak ada")
        r = row[0]
        st = game.status
        now = now_iso()
        end = (r["end_time"] or now) if st.over else None
        pgn = game.to_pgn(r["white_name"], r["black_name"], pgn_headers(r["mode"], r["start_time"], difficulty_label))
        self.db.execute(
            "UPDATE games SET result=?, termination=?, end_time=?, updated_time=?, move_count=?, moves_uci=?,"
            " moves_san=?, pgn=?, final_fen=?, white_secs=?, black_secs=? WHERE id=?",
            (st.result, st.reason if st.over else "in_progress", end, now, len(game.history),
             " ".join(rec.move.uci() for rec in game.history), " ".join(game.san_list()), pgn, game.board.fen(),
             float(white_secs), float(black_secs), game_id))

    def delete(self, game_id: int) -> None:
        self.db.execute("DELETE FROM games WHERE id=?", (game_id,))

    def delete_all(self) -> None:
        self.db.execute("DELETE FROM games")

    # ------------------------------------------------------------------ baca
    @staticmethod
    def _row(r) -> GameRecord:
        return GameRecord(
            id=r["id"], mode=r["mode"], white_name=r["white_name"], black_name=r["black_name"],
            player_name=r["player_name"], human_color=r["human_color"], ai_difficulty=r["ai_difficulty"],
            result=r["result"], termination=r["termination"], start_fen=r["start_fen"], start_time=r["start_time"],
            end_time=r["end_time"], updated_time=r["updated_time"], move_count=r["move_count"],
            moves_uci=r["moves_uci"].split() if r["moves_uci"] else [],
            moves_san=r["moves_san"].split() if r["moves_san"] else [], pgn=r["pgn"], final_fen=r["final_fen"],
            white_secs=r["white_secs"], black_secs=r["black_secs"])

    def get(self, game_id: int) -> GameRecord | None:
        rows = self.db.query("SELECT * FROM games WHERE id=?", (game_id,))
        return self._row(rows[0]) if rows else None

    def _where(self, mode: str | None, search: str | None):
        clauses, params = [], []
        if mode:
            clauses.append("mode = ?")
            params.append(mode)
        if search:
            clauses.append("(white_name LIKE ? OR black_name LIKE ?)")
            params += [f"%{search}%", f"%{search}%"]
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", tuple(params)

    def list(self, mode: str | None = None, search: str | None = None, limit: int = 200, offset: int = 0) -> list[GameRecord]:
        where, params = self._where(mode, search)
        rows = self.db.query(f"SELECT * FROM games{where} ORDER BY start_time DESC, id DESC LIMIT ? OFFSET ?",
                             params + (limit, offset))
        return [self._row(r) for r in rows]

    def count(self, mode: str | None = None, search: str | None = None) -> int:
        where, params = self._where(mode, search)
        return self.db.query(f"SELECT count(*) FROM games{where}", params)[0][0]

    def ai_stats(self) -> dict[str, int]:
        out = {"win": 0, "loss": 0, "draw": 0}
        for rec in self.list(mode="ai", limit=100000):
            o = rec.outcome_for_human()
            if o:
                out[o] += 1
        return out

    # --------------------------------------------------------------- bangun ulang
    @staticmethod
    def to_game(rec: GameRecord) -> ChessGame:
        """Susun ulang ChessGame dari record (validasi ketat: langkah rusak -> ValueError)."""
        game = ChessGame(rec.start_fen)
        for uci in rec.moves_uci:
            try:
                game.push(chess.Move.from_uci(uci))
            except ValueError as exc:
                raise ValueError(f"Data permainan #{rec.id} rusak pada langkah {uci}: {exc}") from exc
        return game
