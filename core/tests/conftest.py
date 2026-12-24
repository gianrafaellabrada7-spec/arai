import pytest

from arai.assistant import Assistant
from arai.brain import account


@pytest.fixture(autouse=True)
def no_real_secrets(monkeypatch):
    """Tests never touch the real key store or start a real sign-in."""
    stored = {}
    monkeypatch.setattr(account, "get_api_key", lambda: stored.get("key"))
    monkeypatch.setattr(account, "set_api_key", lambda key: stored.update(key=key))
    monkeypatch.setattr(account, "delete_api_key", lambda: stored.clear())
    monkeypatch.setattr(account, "open_sign_in", lambda: None)
    return stored


class Events(list):
    def __call__(self, event, data):
        self.append((event, data))

    def named(self, name):
        return [data for event, data in self if event == name]


@pytest.fixture
def events():
    return Events()


@pytest.fixture
async def assistant(tmp_path, events):
    made = Assistant(tmp_path / "data", events)
    yield made
    await made.close()
