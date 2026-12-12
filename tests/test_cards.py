"""Draws cards in different fonts and checks that they are read back."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from screenrecognition.table.cards import rank_of, suit_of

FONTS = [p for p in (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "C:/Windows/Fonts/seguisym.ttf") if Path(p).exists()]


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("width", [31, 56, 116])
@pytest.mark.parametrize("letter,symbol", list(zip("shdc", "♠♥♦♣")))
def test_suits(font, width, letter, symbol):
    card = Image.new("RGB", (width, round(width * 1.4)), (251, 248, 241))
    ink = (200, 16, 46) if letter in "hd" else (22, 24, 26)
    ImageDraw.Draw(card).text((width * .92, width * 1.34), symbol, fill=ink, anchor="rb",
                              font=ImageFont.truetype(font, round(width * .52)))
    assert suit_of(np.asarray(card)) == letter


def test_a_blank_card_has_no_suit():
    assert suit_of(np.full((78, 56, 3), 250, np.uint8)) is None


@pytest.mark.parametrize("text,rank", [
    ("10", "T"), ("1O", "T"), ("0", "Q"), ("O", "Q"), ("K", "K"), ("k", "K"), ("7.", "7"),
    ("1", None), ("", None), ("77", None)])
def test_ranks(text, rank):
    assert rank_of(text) == rank
