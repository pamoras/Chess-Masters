import json
from core.settings_manager import SettingsManager, DEFAULTS


def test_defaults_created_when_missing(tmp_path):
    p = tmp_path / "s.json"
    sm = SettingsManager(p)
    assert p.exists()
    assert sm.get("ai_difficulty") == DEFAULTS["ai_difficulty"]


def test_persist_and_reload(tmp_path):
    p = tmp_path / "s.json"
    sm = SettingsManager(p)
    sm.set("player_name", "Budi")
    assert SettingsManager(p).get("player_name") == "Budi"


def test_corrupt_file_falls_back(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{rusak", encoding="utf-8")
    assert SettingsManager(p).get("sound") is True


def test_unknown_keys_ignored(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"foo": 1, "sound": False}), encoding="utf-8")
    sm = SettingsManager(p)
    assert sm.get("sound") is False and "foo" not in sm.data
