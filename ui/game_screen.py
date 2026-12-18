"""Layar permainan: papan + panel informasi + kontrol."""
from __future__ import annotations

import logging
import math
import random
import sqlite3

import chess
import pygame

from animations.piece_animation import build_sequence_animations
from audio.sound_manager import sfx
from core.ai_controller import AIController
from core.chess_game import ChessGame
from core.chess_rules import color_name, eval_fraction
from core.constants import Colors
from core.difficulty import get_level
from database.game_repository import GameRecord, GameRepository
from core.game_state import GameClock, GameMode, PlayerInfo
from core.move_history import format_rows, last_ply_position
from ui.chess_board import ChessBoard
from ui.components import (Button, get_font, draw_text, draw_glass_panel, draw_soft_shadow, lerp_color,
                           ease_out_cubic, clamp, wrap_text)
from ui.screen_manager import Screen

log = logging.getLogger(__name__)

PAD = 20
ROW_H = 26
CONFIRM_SECONDS = 2.5

MODE_TITLES = {GameMode.LOCAL: "Local Multiplayer", GameMode.AI: "Player vs AI", GameMode.PRACTICE: "Practice Mode"}


class GameScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.game = ChessGame()
        self.mode = GameMode.LOCAL
        self.players = {chess.WHITE: PlayerInfo("Player 1"), chess.BLACK: PlayerInfo("Player 2")}
        self.clock = GameClock()
        self.board = ChessBoard(self.game, self._on_board_move,
                                piece_theme=app.settings.get("piece_theme"),
                                board_theme=app.settings.get("board_theme"))
        self.board.on_illegal = lambda: sfx.play("illegal")
        self.hscroll = 0.0
        self.hscroll_target = 0.0
        self.eval_shown = 0.5
        self.enter_t = 0.0
        self.pending: str | None = None
        self.pending_t = 0.0
        self.overlay_dismissed = False
        self.overlay_t = 0.0
        self.over_wait = 0.0
        self._blur = None
        self._was_over = False
        self._layout_size = None
        self.ai: AIController | None = None
        self.human_color = chess.WHITE
        self.side_choice = "white"
        self.engine_problem: str | None = None
        self._base_white, self._base_black = "Player 1", "Player 2"
        self._start_fen: str | None = None
        self.record_id: int | None = None
        self.difficulty = app.settings.get("ai_difficulty")
        self._result_sound_played = False
        self._result_sound_wait = 0.0
        self.auto_flip = False
        self._flip_target: bool | None = None
        self._flip_wait = 0.0
        self._build_buttons()
        self.new_game()

    # ---------------------------------------------------------------- setup
    def _build_buttons(self):
        g = self._guard
        self.btn_menu = Button("Menu", g("menu", self._to_menu), font_size=16)
        self.ctrl: dict[str, Button] = {
            "new": Button("New Game", g("new", self.new_game), font_size=16),
            "restart": Button("Restart", g("restart", self.restart), font_size=16),
            "undo": Button("Undo Move", self.undo, font_size=16),
            "redo": Button("Redo Move", self.redo, font_size=16),
            "flip": Button("Flip Board", self.board_flip, font_size=16),
            "hint": Button("Hint", self.hint, font_size=16),
            "resign": Button("Resign", g("resign", self.resign), font_size=16),
            "settings": Button("Settings", self.open_settings, font_size=16),
        }
        self.labels = {k: b.text for k, b in self.ctrl.items()}
        self.labels["menu"] = "Menu"
        self.btn_menu_label = "Menu"
        self.over_new = Button("New Game", lambda: self.new_game(), primary=True, font_size=18)
        self.over_view = Button("View Board", self._dismiss_overlay, font_size=18)
        self.prob_cfg = Button("Engine Settings", self._open_engine_settings, primary=True, font_size=18)
        self.prob_menu = Button("Main Menu", lambda: self.app.go_to("main_menu"), font_size=18)

    def configure(self, mode: str = GameMode.LOCAL, side: str = "white", white: str | None = None,
                  black: str | None = None, fen: str | None = None, auto_flip: bool = False) -> None:
        self.mode = mode
        self.side_choice = side
        self._start_fen = fen if mode == GameMode.PRACTICE else None
        self.auto_flip = bool(auto_flip) and mode == GameMode.LOCAL
        name = self.app.settings.get("player_name") or "Player 1"
        self._base_white = white or (name if name != "Player" else "Player 1")
        self._base_black = black or "Player 2"
        self._attach_engine()
        self.new_game()

    # --------------------------------------------------------------- engine AI
    @property
    def ai_color(self) -> bool | None:
        return None if self.mode != GameMode.AI else (not self.human_color)

    def _attach_engine(self) -> None:
        """Hubungkan ke Stockfish bersama. Mode AI wajib punya engine; mode lain memakainya hanya untuk evaluasi."""
        self.engine_problem = None
        engine = self.app.engines.get()
        if engine is None:
            self.ai = None
            if self.mode == GameMode.AI:
                self.engine_problem = "Stockfish tidak ditemukan. Tunjukkan lokasinya di Engine Settings."
            return
        if self.ai is None or self.ai.engine is not engine:
            self.ai = AIController(engine)
        else:
            self.ai.reset()

    def _sync_engine(self) -> None:
        if self.ai is not None and not self.engine_problem:
            self.ai.sync(self.game, self.ai_color, self.difficulty)

    def _resolve_ai_sides(self) -> None:
        self.difficulty = self.app.settings.get("ai_difficulty")
        choice = self.side_choice
        self.human_color = (chess.WHITE if choice == "white" else chess.BLACK if choice == "black"
                            else random.choice([chess.WHITE, chess.BLACK]))
        name = self.app.settings.get("player_name")
        human_name = name if name and name != "Player" else "You"
        self.players[self.human_color] = PlayerInfo(human_name, subtitle=f"{color_name(self.human_color)} \u00b7 You")
        self.players[not self.human_color] = PlayerInfo("Stockfish", True, subtitle="")
        self._refresh_ai_names()
        self.board.flipped = self.human_color == chess.BLACK

    def _refresh_ai_names(self) -> None:
        if self.mode != GameMode.AI:
            return
        ai = self.players[self.ai_color]
        label = get_level(self.difficulty)["label"]
        engine_name = self.ai.engine.name if self.ai and self.ai.engine.name else "Stockfish"
        ai.name = engine_name
        ai.subtitle = f"{color_name(self.ai_color)} \u00b7 AI {label}"

    def on_enter(self):
        self.enter_t = 0.0
        self.pending = None
        for b in list(self.ctrl.values()) + [self.btn_menu, self.over_new, self.over_view]:
            b.reset()

    # -------------------------------------------------------- guarded actions
    def _guard(self, key, fn):
        """Tombol berbahaya: klik pertama minta konfirmasi, klik kedua menjalankan."""
        def wrapper():
            if self.pending == key and self.pending_t > 0:
                self.pending = None
                fn()
            elif key in ("new", "restart", "menu") and (not self.game.history or self.game.is_over):
                fn()  # tidak ada yang akan hilang
            elif key == "resign" and self.game.is_over:
                return
            else:
                self.pending, self.pending_t = key, CONFIRM_SECONDS
        return wrapper

    # ---------------------------------------------------------- game actions
    def new_game(self):
        self._finalize_session()
        self.game.reset(self._start_fen)
        self.clock.reset()
        if self.mode == GameMode.AI:
            self._resolve_ai_sides()
        else:
            practice = self.mode == GameMode.PRACTICE
            self.players[chess.WHITE] = PlayerInfo("White" if practice else self._base_white,
                                                   subtitle="Practice" if practice else "White")
            self.players[chess.BLACK] = PlayerInfo("Black" if practice else self._base_black,
                                                   subtitle="Practice" if practice else "Black")
            self.board.flipped = self.app.settings.get("board_orientation") == "black"
            if self.auto_flip:
                self.board.flipped = self.game.turn == chess.BLACK
        self._reset_view()
        self._sync_engine()

    def restart(self):
        self._finalize_session()
        self.game.reset(self._start_fen)
        self.clock.reset()
        self._reset_view()
        self._sync_engine()

    def _reset_view(self):
        self.board.cancel_all()
        self.board.animator.clear()
        self.board.hidden_squares = set()
        if self.ai is not None:
            self.ai.reset()
        self._blur = None
        self.over_wait = 0.0
        self._result_sound_played = False
        self._result_sound_wait = 0.0
        self.overlay_dismissed = False
        self.overlay_t = 0.0
        self._was_over = False
        self.pending = None
        self.hscroll = self.hscroll_target = 0.0
        self.eval_shown = 0.5

    # Undo/Redo: di mode AI satu giliran penuh (langkah pemain + balasan AI) agar pemain bisa mengulang langkahnya.
    def _undo_plies(self) -> int:
        if not self.game.history:
            return 0
        if self.mode != GameMode.AI:
            return 1
        n = 2 if self.game.turn == self.human_color else 1
        return n if len(self.game.history) >= n else 0

    def _redo_plies(self) -> int:
        if not self.game.can_redo():
            return 0
        if self.mode != GameMode.AI:
            return 1
        if (not self.game.turn) != self.human_color and len(self.game.redo_stack) >= 2:
            return 2
        return 1

    def undo(self):
        if self.game.resigned is not None:          # "un-resign": cukup membuka kembali permainan
            self.game.undo(0)
            self._after_change()
            return
        n = self._undo_plies()
        if n:
            recs = self.game.undo(n)
            self._restore_clock()
            self._after_change()
            self._animate(recs, reverse=True)
            sfx.play("move")

    def redo(self):
        n = self._redo_plies()
        if n:
            recs = self.game.redo(n)
            self._restore_clock()
            self._after_change()
            self._animate(recs, reverse=False)
            sfx.play("move")

    def _animate(self, recs, reverse: bool = False):
        """Mainkan animasi untuk langkah yang SUDAH diterapkan ke game (visual saja)."""
        if not isinstance(recs, list):
            recs = [recs]
        st = self.game.status
        check_sq = None
        if not reverse and st.in_check:
            check_sq = self.game.board.king(self.game.turn)
        self.board.play(build_sequence_animations(recs, reverse, check_sq, mate=st.reason == "checkmate"))

    # ------------------------------------------------------------------- hint
    def _hint_allowed(self) -> bool:
        return bool(self.ai and not self.engine_problem and not self.game.is_over and not self.ai.thinking
                    and not self.ai.hint_pending and not self.ai.error
                    and (self.mode != GameMode.AI or self.game.turn == self.human_color))

    def hint(self):
        if self._hint_allowed():
            self.board.hint = None
            self.ai.request_hint(self.game)

    # ---------------------------------------------------------- error engine
    def _engine_failed(self, message: str) -> None:
        log.error("Engine gagal: %s", message)
        if self.mode == GameMode.AI:
            self.engine_problem = f"Engine bermasalah: {message}"
            self.board.hint = None
        else:
            self.ai = None            # mode lain tetap jalan dengan evaluasi material

    def _open_engine_settings(self):
        def setup():
            self.app.screens.screens["engine_setup"].return_to = "play_setup"
        self.app.go_to("engine_setup", setup=setup)

    def _apply_ai_move(self, move: chess.Move) -> None:
        if self.game.is_over or self.game.turn != self.ai_color or move not in self.game.board.legal_moves:
            log.warning("Langkah AI dibuang (tidak valid untuk posisi sekarang): %s", move)
            self._sync_engine()
            return
        self._on_board_move(move)

    def _restore_clock(self):
        snap = self.game.history[-1].clock if self.game.history else (0.0, 0.0)
        self.clock.restore(snap or (0.0, 0.0))

    def resign(self):
        if not self.game.is_over:
            self.game.resign(self.human_color if self.mode == GameMode.AI else self.game.turn)
            self._after_change()

    def board_flip(self):
        self.board.flip()

    def _to_menu(self):
        self._finalize_session()
        self.app.go_to("main_menu")

    def _on_board_move(self, move: chess.Move):
        try:
            rec = self.game.push(move)
        except ValueError:
            return
        rec.clock = self.clock.snapshot()
        self._after_change()
        self._animate(rec, reverse=False)
        self._play_move_sound(rec)

    def _after_change(self):
        self.board.cancel_all()
        if not self.game.is_over:
            self.overlay_dismissed = False
            self.overlay_t = 0.0
            self.over_wait = 0.0
            self._blur = None
        if not self.game.is_over:
            self._result_sound_played = False
            self._result_sound_wait = 0.0
        self._scroll_history_to_end()
        self._schedule_auto_flip()
        self._persist()
        self._sync_engine()

    # ------------------------------------------------------------ suara
    def _play_move_sound(self, rec) -> None:
        st = self.game.status
        if st.reason == "checkmate":
            name = "checkmate"
        elif st.in_check:
            name = "check"
        elif rec.promotion is not None:
            name = "promote"
        elif rec.rook_move:
            name = "castle"
        elif rec.captured is not None:
            name = "capture"
        else:
            name = "move"
        sfx.play(name)

    def _result_sound_name(self) -> str:
        st = self.game.status
        if st.winner is None:
            return "draw"
        if self.mode == GameMode.AI:
            return "victory" if st.winner == self.human_color else "defeat"
        return "victory"

    # ------------------------------------------------- penyimpanan (SQLite)
    def _difficulty_label(self) -> str | None:
        if self.mode != GameMode.AI:
            return None
        lv = get_level(self.difficulty)
        return f"{lv['label']} (~{lv['elo']})"

    def _persist(self) -> None:
        """Simpan otomatis setelah setiap perubahan. Permainan tanpa langkah tidak disimpan."""
        repo = getattr(self.app, "repo", None)
        if repo is None or not self.game.history:
            return
        try:
            if self.record_id is None:
                human = None
                if self.mode == GameMode.AI:
                    human = "white" if self.human_color == chess.WHITE else "black"
                player = (self.players[self.human_color].name if self.mode == GameMode.AI
                          else self.players[chess.WHITE].name if self.mode == GameMode.LOCAL else None)
                self.record_id = repo.create(
                    self.mode, self.players[chess.WHITE].name, self.players[chess.BLACK].name, self.game.start_fen,
                    player_name=player, human_color=human,
                    ai_difficulty=self.difficulty if self.mode == GameMode.AI else None)
            repo.save_state(self.record_id, self.game, self.clock.elapsed[chess.WHITE],
                            self.clock.elapsed[chess.BLACK], self._difficulty_label())
        except sqlite3.Error as exc:
            log.error("Gagal menyimpan permainan: %s. Penyimpanan dimatikan untuk sesi ini.", exc)
            self.app.repo = None

    def _finalize_session(self) -> None:
        """Dipanggil saat meninggalkan permainan: hapus record kosong (mis. semua langkah di-undo)."""
        rid, repo = self.record_id, getattr(self.app, "repo", None)
        if rid is not None and repo is not None and not self.game.history:
            try:
                repo.delete(rid)
            except sqlite3.Error:
                pass
        self.record_id = None

    def load_record(self, rec: GameRecord) -> None:
        """Lanjutkan permainan tersimpan (dipakai Game History/Review). Mengangkat ValueError bila data rusak."""
        GameRepository.to_game(rec)                       # validasi dulu sebelum mengubah state layar
        self._finalize_session()
        self.mode = rec.mode
        self.side_choice = rec.human_color or "white"
        self._start_fen = rec.start_fen if rec.mode == GameMode.PRACTICE else None
        self._base_white, self._base_black = rec.white_name, rec.black_name
        self.auto_flip = bool(self.app.settings.get("auto_flip")) and rec.mode == GameMode.LOCAL
        self._attach_engine()
        self.game.reset(rec.start_fen)
        for uci in rec.moves_uci:
            self.game.push(chess.Move.from_uci(uci)).clock = (rec.white_secs, rec.black_secs)
        self.clock.reset()
        self.clock.restore((rec.white_secs, rec.black_secs))
        if rec.mode == GameMode.AI:
            self.human_color = chess.WHITE if rec.human_color == "white" else chess.BLACK
            self.difficulty = rec.ai_difficulty or self.app.settings.get("ai_difficulty")
            self.players[self.human_color] = PlayerInfo(rec.player_name or "You",
                                                        subtitle=f"{color_name(self.human_color)} \u00b7 You")
            self.players[not self.human_color] = PlayerInfo("Stockfish", True, subtitle="")
            self._refresh_ai_names()
            self.board.flipped = self.human_color == chess.BLACK
        else:
            practice = rec.mode == GameMode.PRACTICE
            self.players[chess.WHITE] = PlayerInfo("White" if practice else rec.white_name,
                                                   subtitle="Practice" if practice else "White")
            self.players[chess.BLACK] = PlayerInfo("Black" if practice else rec.black_name,
                                                   subtitle="Practice" if practice else "Black")
            self.board.flipped = self.app.settings.get("board_orientation") == "black"
            if self.auto_flip:
                self.board.flipped = self.game.turn == chess.BLACK
        self._reset_view()
        self.record_id = rec.id
        self._scroll_history_to_end()
        self._sync_engine()

    def open_settings(self) -> None:
        self.app.open_settings("game")

    def on_settings_changed(self) -> None:
        s = self.app.settings
        self.board.set_themes(s.get("piece_theme"), s.get("board_theme"))
        self.board.animator.enabled = bool(s.get("animation"))

    def _schedule_auto_flip(self) -> None:
        """Local Multiplayer + auto-flip: papan menghadap pemain yang akan melangkah (setelah animasi selesai)."""
        if self.auto_flip and self.mode == GameMode.LOCAL and not self.game.is_over:
            self._flip_target = self.game.turn == chess.BLACK
            self._flip_wait = 0.35

    def _dismiss_overlay(self):
        self.overlay_dismissed = True

    @property
    def overlay_active(self) -> bool:
        return self.game.is_over and not self.overlay_dismissed

    # --------------------------------------------------------------- layout
    def _layout(self, size):
        if size == self._layout_size:
            return
        self._layout_size = size
        w, h = size
        panel_w = 340 if w >= 1180 else 300
        bar_w, gap_bar, frame = 14, 14, 10
        side_gap = 24
        grid = min(h - 2 * PAD - 2 * frame, w - (2 * PAD + bar_w + gap_bar + side_gap + panel_w + 2 * frame))
        grid = max(320, grid // 8 * 8)
        left_free = w - panel_w - 2 * PAD - side_gap
        group_w = bar_w + gap_bar + grid + 2 * frame
        gx = PAD + max(0, (left_free - group_w) // 2)
        gy = (h - grid) // 2
        self.eval_rect = pygame.Rect(gx, gy, bar_w, grid)
        self.board.set_rect(pygame.Rect(gx + bar_w + gap_bar + frame, gy, grid, grid))
        self.frame_rect = self.board.rect.inflate(2 * frame, 2 * frame)

        self.panel = pygame.Rect(w - PAD - panel_w, PAD, panel_w, h - 2 * PAD)
        inner = self.panel.inflate(-24, -24)
        gap = 10
        y = inner.y
        self.header_rect = pygame.Rect(inner.x, y, inner.w, 34); y += 34 + gap
        self.card_top = pygame.Rect(inner.x, y, inner.w, 76); y += 76 + gap
        self.status_rect = pygame.Rect(inner.x, y, inner.w, 50); y += 50 + gap
        ctrl_h = 4 * 40 + 3 * 8
        card_bottom_y = inner.bottom - ctrl_h - gap - 76
        self.history_rect = pygame.Rect(inner.x, y, inner.w, max(80, card_bottom_y - gap - y))
        self.card_bottom = pygame.Rect(inner.x, card_bottom_y, inner.w, 76)
        cy = inner.bottom - ctrl_h
        bw = (inner.w - 8) // 2
        order = ["new", "restart", "undo", "redo", "flip", "hint", "resign", "settings"]
        for i, key in enumerate(order):
            self.ctrl[key].set_rect(pygame.Rect(inner.x + (i % 2) * (bw + 8), cy + (i // 2) * 48, bw, 40))
        self.btn_menu.set_rect(pygame.Rect(inner.x, self.header_rect.y, 84, 34))

    def on_resize(self, size):
        self._layout_size = None
        self._blur = None

    # ---------------------------------------------------------------- input
    def handle_event(self, event):
        if self.engine_problem:
            self.prob_cfg.handle_event(event)
            self.prob_menu.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.app.go_to("main_menu")
            return
        if self.overlay_active and self.overlay_t > 0.25:
            self.over_new.handle_event(event)
            self.over_view.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self._dismiss_overlay()
            return
        if self.board.handle_event(event):
            return
        if event.type == pygame.MOUSEWHEEL and self.history_rect.collidepoint(pygame.mouse.get_pos()):
            self.hscroll_target = clamp(self.hscroll_target - event.y * 44, 0, self._max_scroll())
            return
        if event.type == pygame.KEYDOWN:
            ctrl = event.mod & pygame.KMOD_CTRL
            if event.key == pygame.K_ESCAPE:
                self.btn_menu.callback()
            elif ctrl and event.key == pygame.K_z:
                self.undo()
            elif ctrl and event.key == pygame.K_y:
                self.redo()
            elif event.key == pygame.K_f and not ctrl:
                self.board_flip()
            return
        self.btn_menu.handle_event(event)
        for b in self.ctrl.values():
            b.handle_event(event)

    # --------------------------------------------------------------- update
    def _rows(self):
        return format_rows(self.game)

    def _max_scroll(self) -> float:
        if not hasattr(self, "history_rect"):          # layar belum pernah digambar (mis. Continue dari History)
            self._layout(self.app.screen.get_size())
        view_h = self.history_rect.h - 30
        return max(0.0, len(self._rows()) * ROW_H + 8 - view_h)

    def _scroll_history_to_end(self):
        self.hscroll_target = self._max_scroll()

    def update(self, dt):
        self._layout(self.app.screen.get_size())
        self.enter_t += dt
        mp = pygame.mouse.get_pos()
        if self.pending:
            self.pending_t -= dt
            if self.pending_t <= 0:
                self.pending = None

        over = self.game.is_over
        if not over and self.mode != GameMode.PRACTICE:
            self.clock.tick(dt, self.game.turn)
        if over and not self._was_over:
            self.overlay_t = 0.0
            self.over_wait = 0.0
            self.overlay_dismissed = False
        self._was_over = over

        self.board.animator.enabled = bool(self.app.settings.get("animation"))
        self._refresh_ai_names()
        interactive = not self.overlay_active and not self.engine_problem
        if self.mode == GameMode.AI:
            interactive = interactive and self.game.turn == self.human_color and not (self.ai and self.ai.thinking)
        self.board.interactive = interactive
        self.board.show_san = self.mode == GameMode.PRACTICE
        self.board.update(dt, mp)
        if self._flip_target is not None:
            if self.board.animating or self.board.promotion is not None or self.game.is_over:
                self._flip_wait = max(self._flip_wait, 0.35)
            else:
                self._flip_wait -= dt
                if self._flip_wait <= 0:
                    self.board.flipped = self._flip_target
                    self._flip_target = None

        # hasil dari engine (dibaca tiap frame; pekerjaan engine ada di thread terpisah)
        if self.ai is not None:
            self.ai.tick(dt)
            for kind, payload in self.ai.poll(can_release=not self.board.animating and self.board.promotion is None):
                if kind == "ai_move":
                    self._apply_ai_move(payload)
                elif kind == "hint":
                    self.board.hint = (payload.from_square, payload.to_square)
                elif kind == "error":
                    self._engine_failed(payload)

        if self.overlay_active and self.overlay_t > 0 and not self._result_sound_played:
            self._result_sound_wait += dt          # jeda agar tidak menumpuk dengan suara checkmate/langkah
            if self._result_sound_wait >= 0.6:
                self._result_sound_played = True
                sfx.play(self._result_sound_name())

        # overlay hasil menunggu animasi langkah terakhir selesai, lalu fade-in
        if self.overlay_active:
            self.over_wait = 0.0 if self.board.animating else self.over_wait + dt
            needed = 0.55 if self.board.animator.enabled else 0.0
            if self.over_wait >= needed:
                self.overlay_t = min(1.0, self.overlay_t + dt / 0.6)
        else:
            self.over_wait = 0.0

        self.hscroll += (self.hscroll_target - self.hscroll) * min(1.0, dt * 12)
        if not self.game.is_over and self.ai is not None and self.ai.eval is not None:
            target_eval = self.ai.eval.white_fraction
        else:
            target_eval = eval_fraction(self.game.board, self.game.status)
        self.eval_shown += (target_eval - self.eval_shown) * min(1.0, dt * 6)

        # label & status tombol
        for key, btn in self.ctrl.items():
            btn.text = "Sure?" if self.pending == key else self.labels[key]
        self.btn_menu.text = "Sure?" if self.pending == "menu" else "Menu"
        self.ctrl["undo"].enabled = (self.game.resigned is not None or self._undo_plies() > 0) and not self.engine_problem
        self.ctrl["redo"].enabled = self._redo_plies() > 0 and not self.engine_problem
        self.ctrl["resign"].enabled = not over and not self.engine_problem and self.mode != GameMode.PRACTICE
        self.ctrl["hint"].enabled = self._hint_allowed()
        if self.ai is not None and self.ai.hint_pending and self.pending != "hint":
            self.ctrl["hint"].text = "Hint..."
        for b in list(self.ctrl.values()) + [self.btn_menu]:
            b.update(dt, mp)
        if self.engine_problem:
            self.prob_cfg.update(dt, mp)
            self.prob_menu.update(dt, mp)
        if self.overlay_active:
            self.over_new.update(dt, mp)
            self.over_view.update(dt, mp)

    # ----------------------------------------------------------------- draw
    def draw(self, surface):
        self._layout(surface.get_size())
        p = ease_out_cubic(clamp(self.enter_t / 0.45))
        self._draw_board_area(surface, p)
        self._draw_panel(surface, p)
        if self.overlay_active and self.overlay_t > 0:
            self._draw_overlay(surface)
        else:
            self._blur = None
        if self.engine_problem:
            self._draw_problem(surface)

    def _draw_board_area(self, surface, p):
        draw_soft_shadow(surface, self.frame_rect, radius=22, spread=22, alpha=int(110 * p), hollow=True)
        draw_glass_panel(surface, self.frame_rect, radius=20, fill=Colors.SECONDARY_BG, fill_alpha=int(235 * p),
                         border_alpha=int(36 * p), ring=34)
        # bar evaluasi (putih di sisi bawah papan secara visual bila tidak di-flip)
        er = self.eval_rect
        pygame.draw.rect(surface, (30, 35, 50), er, border_radius=7)
        white_h = int(er.h * clamp(self.eval_shown))
        light, dark = (236, 236, 240), (28, 31, 42)
        top_color, bottom_color = (dark, light) if not self.board.flipped else (light, dark)
        white_on_bottom = not self.board.flipped
        layer = pygame.Surface(er.size, pygame.SRCALPHA)
        pygame.draw.rect(layer, (*dark, 255), layer.get_rect())
        if white_on_bottom:
            pygame.draw.rect(layer, (*light, 255), pygame.Rect(0, er.h - white_h, er.w, white_h))
        else:
            pygame.draw.rect(layer, (*light, 255), pygame.Rect(0, 0, er.w, white_h))
        mask = pygame.Surface(er.size, pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=7)
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surface.blit(layer, er.topleft)
        pygame.draw.rect(surface, (255, 255, 255, 40), er, width=1, border_radius=7)
        pygame.draw.line(surface, Colors.ACCENT, (er.x, er.centery), (er.right - 1, er.centery), 1)
        label, lead_white = self._eval_label()
        if label:
            at_bottom = lead_white == white_on_bottom
            pos = (er.centerx, er.bottom + 15) if at_bottom else (er.centerx, er.y - 15)
            draw_text(surface, label, get_font(13, True), Colors.TEXT_PRIMARY, pos, anchor="center")

        self.board.draw(surface)

    def _eval_label(self):
        """(teks, apakah putih unggul) untuk label di ujung bar evaluasi."""
        if self.game.is_over:
            return "", True
        if self.ai is not None and self.ai.eval is not None:
            r = self.ai.eval
            return r.label, r.white_fraction >= 0.5
        diff = self.game.material_diff()
        return (f"+{abs(diff)}" if diff else ""), diff > 0

    # ---- panel
    def _draw_panel(self, surface, p):
        draw_glass_panel(surface, self.panel, radius=22, fill=Colors.SECONDARY_BG, fill_alpha=int(165 * p),
                         border_alpha=int(30 * p))
        self.btn_menu.draw(surface, alpha=p)
        draw_text(surface, MODE_TITLES.get(self.mode, ""), get_font(15, True), Colors.ACCENT,
                  (self.header_rect.right, self.header_rect.centery), anchor="midright", alpha=255 * p)

        top_color = chess.WHITE if self.board.flipped else chess.BLACK
        self._draw_player_card(surface, self.card_top, top_color)
        self._draw_player_card(surface, self.card_bottom, not top_color)
        self._draw_status(surface)
        self._draw_history(surface)
        for b in self.ctrl.values():
            b.draw(surface, alpha=p)

    def _draw_player_card(self, surface, rect, color):
        info = self.players[color]
        active = self.game.turn == color and not self.game.is_over
        draw_glass_panel(surface, rect, radius=16, fill=(30, 37, 54), fill_alpha=220,
                         border=Colors.ACCENT if active else (255, 255, 255),
                         border_alpha=210 if active else 26, border_width=2 if active else 1)
        # avatar: raja sesuai warna
        av = pygame.Rect(rect.x + 12, rect.y + 10, 40, 40)
        pygame.draw.circle(surface, (22, 27, 40), av.center, 22)
        king = self.board.pieces.get(chess.Piece(chess.KING, color), 34)
        surface.blit(king, king.get_rect(center=av.center))
        tx = av.right + 12
        draw_text(surface, info.name, get_font(17, True), Colors.TEXT_PRIMARY, (tx, rect.y + 11))
        thinking = self.ai is not None and self.ai.thinking and info.is_ai
        if thinking:
            dots = "." * (1 + int(self.board.t * 3) % 3)
            draw_text(surface, "Thinking" + dots, get_font(13, True), Colors.ACCENT, (tx, rect.y + 33))
            for i in range(3):
                a = 0.5 + 0.5 * math.sin(self.board.t * 6 - i * 0.9)
                pygame.draw.circle(surface, lerp_color((60, 66, 86), Colors.ACCENT, a), (rect.right - 50 + i * 14, rect.y + 54), 4)
        else:
            draw_text(surface, info.subtitle or color_name(color), get_font(13), Colors.TEXT_SECONDARY, (tx, rect.y + 33))
        if active:
            pulse = 0.5 + 0.5 * math.sin(self.board.t * 4)
            pygame.draw.circle(surface, lerp_color(Colors.SUCCESS, (255, 255, 255), pulse * 0.4),
                               (rect.right - (22 if self.mode == GameMode.PRACTICE else 118), rect.y + 20), 5)
        if self.mode != GameMode.PRACTICE:
            draw_text(surface, GameClock.fmt(self.clock.elapsed[color]), get_font(22, True),
                      Colors.TEXT_PRIMARY if active else Colors.TEXT_SECONDARY, (rect.right - 14, rect.y + 20),
                      anchor="midright")
        # bidak yang dimakan
        x = rect.x + 14
        y = rect.y + 56
        step = 14
        for piece in self.game.captured_by(color):
            icon = self.board.pieces.get(piece, 20)
            surface.blit(icon, (x, y - 10))
            x += step
        diff = self.game.material_diff()
        lead = diff if color == chess.WHITE else -diff
        if lead > 0:
            draw_text(surface, f"+{lead}", get_font(13, True), Colors.SUCCESS, (rect.right - 14, y), anchor="midright")

    def _draw_status(self, surface):
        st = self.game.status
        rect = self.status_rect
        if self.ai is not None and not st.over and not self.engine_problem:
            note = None
            if self.mode == GameMode.AI and self.ai.thinking:
                note = ("Starting engine..." if self.ai.starting else "Stockfish is thinking", "Please wait for the reply")
            elif self.ai.hint_pending:
                note = ("Calculating hint...", "Best move will be shown on the board")
            if note:
                draw_text(surface, note[0], get_font(21, True), Colors.ACCENT, (rect.x + 4, rect.y + 2))
                draw_text(surface, note[1], get_font(14), Colors.TEXT_SECONDARY, (rect.x + 4, rect.y + 29))
                return
        if st.over:
            color = Colors.ACCENT if st.winner is None else Colors.SUCCESS
            line1, line2 = st.headline, st.detail
        elif st.in_check:
            color, line1, line2 = Colors.DANGER, "Check!", f"{color_name(st.turn)} to move"
        else:
            color, line1 = Colors.TEXT_PRIMARY, f"{color_name(st.turn)} to move"
            line2 = f"Move {self.game.board.fullmove_number}"
        if self.mode == GameMode.PRACTICE and not st.over:
            line2 += f" \u00b7 {self.game.board.legal_moves.count()} legal moves"
        draw_text(surface, line1, get_font(21, True), color, (rect.x + 4, rect.y + 2))
        draw_text(surface, line2, get_font(14), Colors.TEXT_SECONDARY, (rect.x + 4, rect.y + 29))

    def _draw_history(self, surface):
        rect = self.history_rect
        draw_glass_panel(surface, rect, radius=14, fill=(20, 25, 38), fill_alpha=200, border_alpha=20)
        draw_text(surface, "Move History", get_font(13, True), Colors.TEXT_SECONDARY, (rect.x + 12, rect.y + 8))
        view = pygame.Rect(rect.x + 4, rect.y + 30, rect.w - 8, rect.h - 34)
        rows = self._rows()
        last = last_ply_position(self.game)
        old_clip = surface.get_clip()
        surface.set_clip(view)
        num_w = 38
        col_w = (view.w - num_w - 14) // 2
        font, bold = get_font(15), get_font(15, True)
        if not rows:
            draw_text(surface, "No moves yet", get_font(14), Colors.TEXT_SECONDARY, view.center, anchor="center")
        for i, (num, w_san, b_san) in enumerate(rows):
            y = view.y + 4 + i * ROW_H - int(self.hscroll)
            if y + ROW_H < view.y or y > view.bottom:
                continue
            if i % 2 == 0:
                s = pygame.Surface((view.w, ROW_H), pygame.SRCALPHA)
                s.fill((255, 255, 255, 8))
                surface.blit(s, (view.x, y))
            draw_text(surface, f"{num}.", font, Colors.TEXT_SECONDARY, (view.x + 8, y + 4))
            for col, san in enumerate((w_san, b_san)):
                if not san:
                    continue
                cx = view.x + num_w + col * col_w
                is_last = last == (i, col)
                if is_last:
                    pygame.draw.rect(surface, Colors.ACCENT, pygame.Rect(cx - 4, y + 2, col_w - 6, ROW_H - 4),
                                     border_radius=6)
                draw_text(surface, san, bold if is_last else font,
                          Colors.BACKGROUND if is_last else Colors.TEXT_PRIMARY, (cx + 2, y + 4))
        surface.set_clip(old_clip)
        # scrollbar
        max_s = self._max_scroll()
        if max_s > 0:
            track = pygame.Rect(rect.right - 7, view.y + 2, 3, view.h - 4)
            pygame.draw.rect(surface, (255, 255, 255, 25), track, border_radius=2)
            thumb_h = max(24, int(track.h * view.h / (view.h + max_s)))
            ty = track.y + int((track.h - thumb_h) * (self.hscroll / max_s))
            pygame.draw.rect(surface, Colors.ACCENT, pygame.Rect(track.x, ty, 3, thumb_h), border_radius=2)

    # ---- overlay hasil
    def _make_blur(self, surface):
        """Blur cepat: perkecil lalu perbesar (smoothscale) dari snapshot papan saat overlay mulai."""
        br = self.board.rect
        snap = surface.subsurface(br).copy()
        small = pygame.transform.smoothscale(snap, (max(8, br.w // 14), max(8, br.h // 14)))
        blurred = pygame.transform.smoothscale(small, br.size).convert_alpha()
        mask = pygame.Surface(br.size, pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=12)
        blurred.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return blurred

    def _draw_overlay(self, surface):
        p = ease_out_cubic(self.overlay_t)
        br = self.board.rect
        if self._blur is None or self._blur.get_size() != br.size:
            self._blur = self._make_blur(surface)
        self._blur.set_alpha(int(255 * p))
        surface.blit(self._blur, br.topleft)
        dim = pygame.Surface(br.size, pygame.SRCALPHA)
        pygame.draw.rect(dim, (8, 10, 16, int(150 * p)), dim.get_rect(), border_radius=12)
        surface.blit(dim, br.topleft)
        st = self.game.status
        card = pygame.Rect(0, 0, min(400, br.w - 40), 230)
        card.center = (br.centerx, br.centery + int((1 - p) * 24))
        draw_soft_shadow(surface, card, radius=22, spread=20, alpha=int(110 * p))
        draw_glass_panel(surface, card, radius=22, fill=Colors.SECONDARY_BG, fill_alpha=int(250 * p),
                         border=Colors.ACCENT, border_alpha=int(220 * p), border_width=2)
        title_color = Colors.ACCENT if st.winner is None else Colors.SUCCESS
        draw_text(surface, st.headline, get_font(34, True), title_color, (card.centerx, card.y + 52),
                  anchor="center", alpha=255 * p)
        draw_text(surface, st.detail, get_font(17), Colors.TEXT_PRIMARY, (card.centerx, card.y + 94),
                  anchor="center", alpha=255 * p)
        draw_text(surface, f"{len(self.game.history)} moves played", get_font(14), Colors.TEXT_SECONDARY,
                  (card.centerx, card.y + 120), anchor="center", alpha=255 * p)
        bw = (card.w - 60) // 2
        self.over_new.set_rect(pygame.Rect(card.x + 20, card.bottom - 66, bw, 46))
        self.over_view.set_rect(pygame.Rect(card.x + 40 + bw, card.bottom - 66, bw, 46))
        self.over_new.draw(surface, alpha=p)
        self.over_view.draw(surface, alpha=p)

    # ---- kartu masalah engine
    def _draw_problem(self, surface):
        br = self.board.rect
        dim = pygame.Surface(br.size, pygame.SRCALPHA)
        pygame.draw.rect(dim, (8, 10, 16, 200), dim.get_rect(), border_radius=12)
        surface.blit(dim, br.topleft)
        card = pygame.Rect(0, 0, min(460, br.w - 40), 260)
        card.center = br.center
        draw_soft_shadow(surface, card, radius=22, spread=20, alpha=110)
        draw_glass_panel(surface, card, radius=22, fill=Colors.SECONDARY_BG, fill_alpha=250, border=Colors.DANGER,
                         border_alpha=230, border_width=2)
        draw_text(surface, "Engine Problem", get_font(28, True), Colors.DANGER, (card.centerx, card.y + 40), anchor="center")
        for i, line in enumerate(wrap_text(self.engine_problem or "", get_font(16), card.w - 60)[:4]):
            draw_text(surface, line, get_font(16), Colors.TEXT_PRIMARY, (card.centerx, card.y + 86 + i * 23), anchor="center")
        bw = (card.w - 60) // 2
        self.prob_cfg.set_rect(pygame.Rect(card.x + 20, card.bottom - 66, bw, 46))
        self.prob_menu.set_rect(pygame.Rect(card.x + 40 + bw, card.bottom - 66, bw, 46))
        self.prob_cfg.draw(surface)
        self.prob_menu.draw(surface)
