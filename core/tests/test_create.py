import json

import pytest

from arai.create.space import SHAPES, STYLES, Space


@pytest.fixture
def space(tmp_path):
    return Space(tmp_path / "create.json", lambda state: None)


async def test_a_brain_can_build_change_and_take_back(assistant, events):
    call = assistant.tools.call
    made = await call("create_object", {"shape": "box", "width": 10, "height": "30", "depth": 5})
    assert made.ok and "width 10, height 30, depth 5" in made.text
    assert events.named("create.changed")[-1]["by"] == "arai"
    doubled = await call("change_object", {"object": "selected", "scale": 2, "color": "red"})
    assert "width 20, height 60, depth 10" in doubled.text and "bottom 0" in doubled.text
    await call("undo_in_space", {})
    assert assistant.space.get(1).size == (10, 30, 5)
    assert not assistant.gate.pending()
    assert assistant.log.all()[0]["decision"] == "automatic"


async def test_a_brain_gets_told_what_went_wrong(assistant):
    call = assistant.tools.call
    for tool, arguments, words in [
        ("create_object", {"shape": "dragon"}, "The shapes are"),
        ("create_object", {"shape": "box", "width": -4}, "greater than"),
        ("create_object", {"shape": "box", "width": "wide"}, "has to be a number"),
        ("create_object", {"shape": "box", "width": float("nan")}, "finite"),
        ("create_object", {"shape": "box", "color": "url(x)"}, "colour"),
        ("change_object", {"object": "selected", "scale": 2}, "Nothing is selected"),
        ("remove_object", {"object": "lamp"}, "no object called"),
        ("undo_in_space", {}, "nothing to undo"),
    ]:
        result = await call(tool, arguments)
        assert not result.ok and words in result.text, (tool, arguments, result.text)
    assert not assistant.space.objects


async def test_things_can_be_stacked(assistant):
    call = assistant.tools.call
    await call("create_object", {"shape": "box", "name": "Leg", "height": 40, "width": 5})
    await call("create_object", {"shape": "box", "name": "Top", "x": 0, "bottom": 40, "height": 3})
    top = assistant.space.find("top")
    assert top.position == (0, 41.5, 0) and top.bottom == 40
    await call("change_object", {"object": "Top", "height": 5, "bottom": 40})
    assert assistant.space.find("top").bottom == 40


def test_new_objects_do_not_land_inside_others(space):
    first, second = space.add("box"), space.add("sphere")
    assert second.position[0] - 10 > first.position[0] + 10
    assert [space.add("box").name, space.add("box").name] == ["Box 2", "Box 3"]


def test_growing_keeps_it_on_the_floor_unless_it_was_lifted(space):
    item = space.add("box")
    assert space.update(item.id, {"size": (20, 50, 20)}).bottom == 0
    lifted = space.update(item.id, {"position": (0, 90, 0)})
    assert space.update(item.id, {"size": (20, 10, 20)}).position == lifted.position


def test_undo_and_redo(space):
    item = space.add("box")
    space.remove(item.id)
    space.undo()
    assert space.get(item.id) == item
    space.redo()
    assert not space.objects
    space.undo()
    space.add("cone")
    assert not space.state()["can_redo"]
    with pytest.raises(ValueError, match="nothing to redo"):
        space.redo()
    # An undone object's number is not given to a different one.
    space.undo()
    space.clear()
    assert space.add("box").id > item.id


def test_a_bad_change_leaves_everything_as_it_was(space):
    item = space.add("box")
    for changes in ({"id": 9}, {"size": (1, 2)}, {"size": (0, 1, 1)}, {"style": "x"}):
        with pytest.raises(ValueError):
            space.update(item.id, changes)
    assert space.get(item.id) == item


def test_the_space_is_kept_and_a_damaged_file_is_set_aside(space, tmp_path):
    item = space.add("ring", color="gold")
    assert Space(space.file, lambda state: None).get(item.id) == item
    space.file.write_text("{ not json")
    assert Space(space.file, lambda state: None).objects == {}
    assert (tmp_path / "create.damaged.json").read_text() == "{ not json"
    json.dumps(space.state())


def test_a_copy_stands_beside_the_original_and_shares_its_look(space):
    item = space.add("star", name="Badge", color="gold", style="metal", rotation=(0, 45, 0))
    copy = space.duplicate(item.id)
    assert (copy.size, copy.rotation, copy.color, copy.style, copy.bottom) == (
        item.size, item.rotation, item.color, item.style, item.bottom,
    )  # fmt: skip
    assert copy.position[0] >= item.position[0] + item.size[0]
    assert [copy.name, space.duplicate(copy.id).name] == ["Badge 2", "Badge 3"]


async def test_arai_can_copy_and_use_every_shape_and_look(assistant):
    for shape in SHAPES:
        assert (await assistant.tools.call("create_object", {"shape": shape})).ok
    for style in STYLES:
        assert (await assistant.tools.call("change_object", {"object": "star", "style": style})).ok
    result = await assistant.tools.call("copy_object", {"object": "heart"})
    assert result.ok and "Heart 2" in result.text


async def test_hand_control_can_be_adjusted_by_asking(assistant):
    result = await assistant.tools.call("change_setting", {"setting": "snap_cm", "value": "5 cm"})
    assert result.ok and assistant.settings.current.snap_cm == 5
    await assistant.tools.call("change_setting", {"setting": "hand_grip", "value": "easy"})
    assert assistant.settings.current.hand_grip == "easy"
