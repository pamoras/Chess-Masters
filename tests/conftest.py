"""Semua tes memakai database sementara; tidak pernah menyentuh data/chessmaster.db milik pengguna."""
import pytest

import database.db as dbmod


@pytest.fixture(autouse=True)
def _isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(dbmod, "DEFAULT_PATH", tmp_path / "test_games.db")
    yield


@pytest.fixture
def ui_app(tmp_path, monkeypatch):
    """Pabrik App untuk tes UI Tahap 7: DB & settings sementara, engine palsu, animasi mati secara default."""
    import os
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    import pygame
    import core.export as export_mod
    import core.settings_manager as sm
    from tests.fakes import FakeManager
    monkeypatch.setattr(sm.SettingsManager.__init__, "__defaults__", (tmp_path / "settings.json",))
    monkeypatch.setattr(export_mod, "EXPORT_DIR", tmp_path / "exports")

    def factory(engine=None, animation=False):
        from main import App
        from ui.components import clear_caches
        clear_caches()
        app = App()
        app.engines = FakeManager(engine)
        app.settings.set("animation", animation)
        return app

    yield factory
    pygame.quit()
    from ui.components import clear_caches
    clear_caches()
