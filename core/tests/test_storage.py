import pytest

from arai.config import Settings, SettingsStore
from arai.database import open_database
from arai.memory.store import MemoryStore


def test_memory_search_follows_edits_and_deletes():
    memory = MemoryStore(open_database(":memory:"))
    item = memory.add("My telescope eyepiece is 6 mm")
    memory.add("Paboritong kulay ay asul")
    assert [m["id"] for m in memory.search("what telescope do I own?")] == [item["id"]]
    memory.update(item["id"], "The camera budget is 30000 pesos")
    assert memory.search("telescope") == []
    assert len(memory.search("camera")) == 1
    memory.delete(item["id"])
    assert memory.search("camera") == []


def test_memory_search_treats_operators_as_words():
    memory = MemoryStore(open_database(":memory:"))
    memory.add("quotes and stars")
    assert memory.search('"quotes" AND * NEAR( -') != []
    assert memory.search("?!") == []


def test_settings_survive_restart_and_reject_mistakes(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.update({"brain": "local"})
    assert SettingsStore(path).current.brain == "local"
    for bad in ({"brain": "gpt"}, {"nope": 1}, {"ollama_url": "http://example.com"}):
        with pytest.raises(ValueError):
            store.update(bad)
    assert store.current.brain == "local"


def test_damaged_settings_are_kept_aside(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{oops")
    assert SettingsStore(path).current == Settings()
    assert (tmp_path / "settings.broken.json").read_text() == "{oops"


def test_newer_database_is_refused(tmp_path):
    path = tmp_path / "arai.db"
    db = open_database(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(RuntimeError):
        open_database(path)
