from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from screenrecognition.table.handlog import parse_lines
from screenrecognition.table.screen import CoachScreen

PICTURES = Path(__file__).parent / "pictures"


@pytest.fixture(scope="module")
def screen():
    return CoachScreen()


def picture(name):
    return Image.open(PICTURES / name).convert("RGB")


def test_reads_the_hand_log_from_top_to_bottom(screen):
    view = screen.look(picture("six-players-showdown.png"))
    assert parse_lines(view.log_lines()) == [
        ("win", "Mika", 100, "a pair of fives"), ("show", "Sam", "a pair of threes"),
        ("show", "Mika", "a pair of fives"), ("show", "You", "king high"),
        ("check", "Mika"), ("check", "You"), ("check", "Sam"), ("street", "River")]


def test_reads_the_finished_table(screen):
    table = screen.look(picture("six-players-showdown.png")).read_table()
    assert table.dealer == "Mika"
    assert table.pot == 100
    assert table.board == ["Qs", "3s", "4h", "6c", "5d"]
    assert {n: (s.chips, s.cards) for n, s in table.seats.items()} == {
        "You": (395, ["Th", "Kh"]), "Rosa": (1000, None), "Dev": (930, None),
        "Mika": (1540, ["5h", "9d"]), "Sam": (885, ["3d", "8d"]), "Lou": (2250, None)}


def test_finds_the_coach_inside_a_bigger_screen(screen):
    desktop = Image.new("RGB", (2200, 1300), (70, 40, 90))
    desktop.paste(picture("six-players-showdown.png"), (400, 250))
    view = screen.look(desktop)
    assert len(parse_lines(view.log_lines())) == 8
    assert view.read_table().board == ["Qs", "3s", "4h", "6c", "5d"]


def test_other_pictures_have_no_coach_in_them():
    other = Image.new("RGB", (1200, 800), "white")
    ImageDraw.Draw(other).text((100, 100), "Hand log of my ship", fill="black", font_size=40)
    assert CoachScreen().look(other) is None


@pytest.mark.parametrize("size", range(16, 64, 3))
def test_dealer_button_is_found_at_any_size(size):
    from screenrecognition.table.screen import View
    felt = Image.new("RGB", (900, 500), (8, 23, 16))
    draw = ImageDraw.Draw(felt)
    x, y = 400 + size * 3, 200 - size // 2
    draw.ellipse((x, y, x + size, y + size), fill="white")
    draw.text((x + size / 2, y + size / 2), "D", fill="black", anchor="mm", font_size=size // 2)
    draw.rectangle((100, 100, 100 + size, 100 + size), fill="white")  # not round
    names = {"Rosa": (400, 210, size), "Dev": (120, 120, size), "Mika": (780, 210, size)}
    assert View._dealer(np.asarray(felt), names) == "Rosa"


def test_tiny_amounts_are_read_when_players_are_broke(screen):
    seats = screen.look(picture("broke-players.png")).read_table().seats
    assert {name: seats[name].chips for name in ("You", "Rosa", "Mika", "Lou")} == {
        "You": 0, "Rosa": 0, "Mika": 0, "Lou": 5}


def test_a_closer_look_finds_chips_the_first_look_missed(screen):
    view = screen.look(picture("broke-players.png"))
    area = view._felt()
    texts = screen.table_reader().find(area)
    for name in ("You", "Rosa", "Mika", "Lou"):
        x, y, h = next((x + w / 2, y + h / 2, h) for text, x, y, w, h in texts if text == name)
        assert view._look_closer(area, (x, y, h)) == (5 if name == "Lou" else 0)


def test_the_real_table_is_used_when_a_small_preview_is_also_in_sight():
    real = picture("six-players-showdown.png")
    older = picture("broke-players.png")
    desktop = Image.new("RGB", (2400, 1100), (40, 40, 40))
    desktop.paste(older.resize((older.width * 55 // 100, older.height * 55 // 100)), (20, 100))
    desktop.paste(real, (880, 120))
    view = CoachScreen().look(desktop)
    assert parse_lines(view.log_lines())[0] == ("win", "Mika", 100, "a pair of fives")
    assert view.read_table().board == ["Qs", "3s", "4h", "6c", "5d"]
