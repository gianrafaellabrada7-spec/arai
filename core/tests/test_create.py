import json

import pytest

from arai.create.forms import PLAIN_SHAPES, POLYGONS, Part, assembled
from arai.create.space import STYLES, Space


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
    for shape in (*PLAIN_SHAPES, *POLYGONS):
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


# Shapes of your own


def test_a_square_becomes_a_hexagon_and_back(space):
    box = space.add("box")
    hexagon = space.update(box.id, {"sides": 6})
    assert (hexagon.shape, hexagon.sides) == ("prism", 6)
    # An even hexagon is less deep than it is wide, and still stands on the floor.
    assert hexagon.size == pytest.approx((20, 20, 17.32), abs=0.01) and hexagon.bottom == 0
    square = space.update(box.id, {"sides": 4})
    assert square.size == pytest.approx((20, 20, 20))
    assert space.update(box.id, {"shape": "box"}).sides is None
    assert space.update(box.id, {"shape": "cone"}).shape == "cone"
    assert space.update(box.id, {"sides": 5}).shape == "pyramid"


def test_pulling_a_corner_out_leaves_the_others_where_they_were(space):
    box = space.add("box", rotation=(0, 0, 90))
    # Seen from the front, the top right corner goes 10 cm further right.
    item = space.reshape(box.id, [[-10, -10], [10, -10], [20, 10], [-10, 10]], "front")
    assert item.shape == "custom" and item.size == pytest.approx((30, 20, 20))
    # Its own right is up in the space, because it is turned a quarter.
    assert item.position == pytest.approx((0, 15, 0))
    assert item.outline[2] == (0.5, 0.5) and item.outline[1][0] == pytest.approx(1 / 6, abs=1e-4)
    space.undo()
    assert space.get(box.id) == box


def test_an_outline_can_be_a_floor_plan_or_be_spun(space):
    plan = space.reshape(space.add("box").id, [[0, 0], [30, 0], [0, 40]], "top")
    assert plan.size == (30, 20, 40) and plan.position == pytest.approx((15, 10, -20))
    vase = space.reshape(space.add("cylinder").id, [[0, -10], [12, -10], [6, 10], [0, 10]], "spin")
    assert vase.size == (24, 20, 24) and vase.outline[1] == (0.5, -0.5)


def test_outlines_that_make_no_sense_are_refused(space):
    box = space.add("box")
    for outline, words in [
        ([[0, 0], [10, 10], [10, 0], [0, 10]], "flat|cross"),
        ([[0, 0], [10, 10], [10, 0], [0, 14]], "cross"),
        ([[0, 0], [10, 0]], "at least 3"),
        ([[0, 0], [5, 0], [10, 0]], "flat"),
        ([[0, 0], ["a", 0], [10, 0]], "a list"),
        ("nonsense", "a list"),
        ([[0, 0], [float("inf"), 0], [10, 5]], "within"),
        ([[i, i % 7] for i in range(200)], "at most"),
    ]:
        with pytest.raises(ValueError, match=words):
            space.reshape(box.id, outline)
    assert space.get(box.id) == box


async def test_arai_can_shape_things(assistant):
    call, find = assistant.tools.call, assistant.space.find
    made = await call("create_object", {"shape": "octagon", "width": 10})
    assert made.ok and "Prism" in made.text and "8 sides" in made.text
    assert find("prism").size == pytest.approx((10, 10, 10))
    await call("change_object", {"object": "prism", "twist": 90, "top": 0.5, "hole": 0.3})
    assert (find("prism").twist, find("prism").top, find("prism").hole) == (90, 0.5, 0.3)
    vase = {"name": "Vase", "outline": [[4, 0], [8, 10], [3, 25]], "drawn": "spin", "smooth": True}
    assert (await call("create_object", vase)).ok
    assert find("vase").size[1] == 25 and len(find("vase").outline) > 60
    wrong = await call("create_object", {"shape": "sphere", "sides": 6})
    assert not wrong.ok and "sides can't be set" in wrong.text
    assert "a shape" not in (await call("create_object", {"shape": "torus"})).text
    changed = await call("change_object", {"object": "ring", "outline": [[0, 0], [9, 0], [0, 9]]})
    assert changed.ok and find("ring").size == (9, 9, 20)


HOUSE = [
    {"shape": "box", "width": 20, "height": 10, "depth": 10, "color": "white"},
    {"shape": "pyramid", "width": 24, "height": 8, "depth": 14, "bottom": 10, "color": "red"},
    {"outline": [[0, 0], [2, 0], [2, 3], [0, 3]], "depth": 1, "x": 5, "z": 5},
]


async def test_a_model_is_one_object_made_of_parts(assistant):
    call, find = assistant.tools.call, assistant.space.find
    made = await call("create_model", {"name": "House", "parts": HOUSE})
    assert made.ok and "model of 3 parts" in made.text
    house = find("house")
    assert house.size == pytest.approx((24, 18, 14)) and house.bottom == 0
    assert house.parts[1].position == pytest.approx((0, 5, 0))
    await call("change_object", {"object": "house", "scale": 2, "x": 50})
    details = (await call("look_at_space", {"object": "house"})).text
    assert '"width": 40.0' in details and '"bottom": 20.0' in details
    rebuilt = {"name": "House", "object": "house", "parts": HOUSE[:2]}
    assert (await call("create_model", rebuilt)).ok
    assert len(find("house").parts) == 2 and find("house").position[0] == 50
    copy = assistant.space.duplicate(find("house").id)
    assert copy.parts == find("house").parts
    assert Space(assistant.space.file, lambda state: None).objects == assistant.space.objects


async def test_a_model_says_which_part_is_wrong(assistant):
    for parts, words in [
        ([{"shape": "box"}, {"shape": "dragon"}], "Part 2: The shapes are"),
        ([{"shape": "model"}], "Part 1"),
        (["box"], "Part 1"),
        ([], "at least one"),
        ([{"shape": "box"}] * 61, "at most 60"),
        ("box", "list"),
    ]:
        result = await assistant.tools.call("create_model", {"name": "X", "parts": parts})
        assert not result.ok and words in result.text, result.text
    assert not assistant.space.objects


def test_a_turned_part_takes_up_the_room_it_really_needs():
    pole = Part(shape="cylinder", position=(0, 0, 0), size=(2, 20, 2), rotation=(0, 0, 90))
    _, _, size = assembled([pole])
    assert size == pytest.approx((20, 2, 2))
