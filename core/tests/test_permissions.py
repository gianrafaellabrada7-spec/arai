import asyncio
import os
import sys

import pytest

from arai.permissions.gate import Action, Level
from arai.permissions.paths import PathNotAllowed, is_private, resolve

from .helpers import next_request


async def answered(assistant, tool, arguments, answer):
    call = asyncio.create_task(assistant.tools.call(tool, arguments))
    request = await next_request(assistant)
    assistant.gate.answer(request["id"], answer)
    return await call, request


async def test_reading_waits_for_approval(assistant, tmp_path):
    file = tmp_path / "notes.txt"
    file.write_text("kumusta")
    result, request = await answered(assistant, "read_file", {"path": str(file)}, "once")
    assert result.ok and result.text == "kumusta"
    assert request["detail"] == str(file)
    entry = assistant.log.all()[0]
    assert (entry["decision"], entry["outcome"]) == ("approved", "done")


async def test_refusal_does_nothing(assistant, tmp_path):
    target = tmp_path / "new"
    result, _ = await answered(assistant, "create_folder", {"path": str(target)}, "denied")
    assert not result.ok and not target.exists()
    assert assistant.log.all()[0]["outcome"] == "not run"


async def test_always_covers_subfolders_but_not_siblings_or_writing(assistant, tmp_path):
    inside, outside = tmp_path / "a", tmp_path / "ab"
    (inside / "deep").mkdir(parents=True)
    outside.mkdir()
    for folder in (inside, inside / "deep", outside):
        (folder / "f.txt").write_text("x")
    await answered(assistant, "read_file", {"path": str(inside / "f.txt")}, "always")
    again = await assistant.tools.call("read_file", {"path": str(inside / "deep" / "f.txt")})
    assert again.ok
    refused, _ = await answered(assistant, "read_file", {"path": str(outside / "f.txt")}, "denied")
    assert not refused.ok
    written, _ = await answered(
        assistant, "write_file", {"path": str(inside / "g.txt"), "content": "y"}, "denied"
    )
    assert not written.ok


async def test_replacing_a_file_always_asks(assistant, tmp_path):
    file = tmp_path / "f.txt"
    created, _ = await answered(
        assistant, "write_file", {"path": str(file), "content": "one"}, "always"
    )
    assert created.ok
    call = asyncio.create_task(
        assistant.tools.call("write_file", {"path": str(file), "content": "two"})
    )
    request = await next_request(assistant)
    assert request["level"] == "risky" and request["always_label"] is None
    with pytest.raises(ValueError):
        assistant.gate.answer(request["id"], "always")
    assert file.read_text() == "one"
    assistant.gate.answer(request["id"], "once")
    assert (await call).ok and file.read_text() == "two"


async def test_file_that_appears_while_waiting_is_not_overwritten(assistant, tmp_path):
    file = tmp_path / "f.txt"
    call = asyncio.create_task(
        assistant.tools.call("write_file", {"path": str(file), "content": "mine"})
    )
    request = await next_request(assistant)
    file.write_text("someone else's")
    assistant.gate.answer(request["id"], "once")
    assert not (await call).ok
    assert file.read_text() == "someone else's"


@pytest.mark.parametrize("name", [".ssh/id_ed25519", "project/.env", "keys/server.pem"])
async def test_secret_places_are_never_opened(assistant, tmp_path, name):
    file = tmp_path / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("secret")
    result = await assistant.tools.call("read_file", {"path": str(file)})
    assert not result.ok and "secret" not in result.text
    assert assistant.log.all()[0]["decision"] == "blocked"


async def test_own_data_is_off_limits(assistant):
    database = assistant.data_dir / "arai.db"
    result = await assistant.tools.call("read_file", {"path": str(database)})
    assert not result.ok
    with pytest.raises(ValueError):
        assistant.allow_folder(str(assistant.data_dir))


@pytest.mark.skipif(sys.platform == "win32", reason="Links need extra rights on Windows")
async def test_link_is_judged_by_where_it_leads(assistant, tmp_path):
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "key").write_text("secret")
    (tmp_path / "ok").mkdir()
    os.symlink(tmp_path / ".ssh" / "key", tmp_path / "ok" / "notes.txt")
    assistant.allow_folder(str(tmp_path / "ok"))
    result = await assistant.tools.call("read_file", {"path": str(tmp_path / "ok/notes.txt")})
    assert not result.ok


@pytest.mark.parametrize("raw", ["\\\\server\\share\\a", "//server/share/a", "relative.txt", " "])
def test_unusable_paths(raw):
    with pytest.raises(PathNotAllowed):
        resolve(raw)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths")
def test_windows_paths(tmp_path):
    with pytest.raises(PathNotAllowed):
        resolve(str(tmp_path / "f.txt") + ":hidden")
    vault = resolve(r"C:\Users\x\AppData\Local\Microsoft\Credentials\abc")
    assert is_private(vault, tmp_path)
    assert is_private(resolve(r"C:\Users\x\.SSH\id"), tmp_path)


async def test_unanswered_request_expires(assistant):
    assistant.gate.timeout = 0.01
    decision = await assistant.gate.check(Action("t", Level.RISKY, "Risky", ""))
    assert not decision.allowed
    assert assistant.log.all()[0]["decision"] == "expired"


async def test_bad_arguments_never_reach_the_gate(assistant):
    assert not (await assistant.tools.call("read_file", {})).ok
    assert not (await assistant.tools.call("format_disk", {})).ok
    assert assistant.log.all() == []
