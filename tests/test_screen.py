from pathlib import Path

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
