import pytest

from arai.permissions.paths import folders_in
from arai.tools import opening

from .helpers import next_request


@pytest.fixture
def opened(monkeypatch, tmp_path):
    """What would have been opened, and with what."""
    seen = []
    monkeypatch.setattr(opening, "show_with_default_app", lambda path: seen.append(("app", path)))
    monkeypatch.setattr(
        opening, "start_editor", lambda program, path: seen.append((program.name, path))
    )
    monkeypatch.setattr(opening, "find_vs_code", lambda: tmp_path / "Code.exe")
    return seen


@pytest.fixture
def folder(assistant, tmp_path):
    root = tmp_path / "School"
    (root / "BANTAY" / "node_modules").mkdir(parents=True)
    for name in ("Thévenin notes.pdf", "BANTAY/main.py", "BANTAY/setup.exe", "BANTAY/.env"):
        (root / name).write_text("x")
    (root / "BANTAY" / "node_modules" / "main.py").write_text("x")
    assistant.allow_folder(str(root))
    return root


async def find(assistant, name):
    return (await assistant.tools.call("find_files", {"name": name})).text


async def test_finding_needs_a_folder_first(assistant):
    result = await assistant.tools.call("find_files", {"name": "notes"})
    assert not result.ok and "Settings" in result.text


async def test_files_are_found_by_rough_names(assistant, folder):
    assert "Thévenin notes.pdf" in await find(assistant, "thevenin")
    assert "Thévenin notes.pdf" in await find(assistant, "Tevenin notes")
    assert (await find(assistant, "bantay")).startswith(str(folder / "BANTAY"))
    found = await find(assistant, "main.py")
    assert str(folder / "BANTAY" / "main.py") in found and "node_modules" not in found
    assert "Nothing" in await find(assistant, "env")
    assert "Nothing" in await find(assistant, "quarterly report")


async def test_files_in_added_folders_open_straight_away(assistant, folder, opened):
    for name in ("Thévenin notes.pdf", "BANTAY", "BANTAY/main.py"):
        assert (await assistant.tools.call("open_file", {"path": str(folder / name)})).ok
    assert opened == [
        ("app", folder / "Thévenin notes.pdf"),
        ("app", folder / "BANTAY"),
        ("Code.exe", folder / "BANTAY" / "main.py"),  # In the editor, so it can't run.
    ]
    assert (await assistant.tools.call("open_in_vs_code", {"path": str(folder / "BANTAY")})).ok
    assert opened[-1] == ("Code.exe", folder / "BANTAY")


@pytest.mark.parametrize("name", ["BANTAY/setup.exe", "../outside.pdf"])
async def test_programs_and_other_folders_ask_first(assistant, folder, opened, name):
    import asyncio

    path = folder / name
    path.write_text("x")
    work = asyncio.create_task(assistant.tools.call("open_file", {"path": str(path)}))
    request = await next_request(assistant)
    assert not opened
    assert (request["always_label"] is None) == name.endswith(".exe")
    assistant.gate.answer(request["id"], "denied")
    assert not (await work).ok and not opened


async def test_secrets_never_open(assistant, folder, opened):
    result = await assistant.tools.call("open_file", {"path": str(folder / "BANTAY" / ".env")})
    assert not result.ok and not opened


def test_a_folder_inside_another_is_searched_once(tmp_path):
    grants = [{"key": f"read:{tmp_path / name}"} for name in ("a", "a/b", "ab")]
    grants.append({"key": "create:/elsewhere"})
    assert folders_in(grants) == [str(tmp_path / "a"), str(tmp_path / "ab")]
