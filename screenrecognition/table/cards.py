"""Finds playing cards in a picture and reads their suits."""

from functools import cache
from pathlib import Path

import cv2
import numpy as np

IVORY = np.array([251, 248, 241])
# If two suits match this closely, it's safer to say "can't tell".
TOO_CLOSE = 0.006


def shape(ink):
    """Cut a drawing (0 to 1) down to its edges and make it a standard size."""
    rows, columns = np.where(ink.max(1) > 0.4)[0], np.where(ink.max(0) > 0.4)[0]
    tight = ink[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
    return cv2.resize(tight.astype(np.float32), (24, 24), interpolation=cv2.INTER_AREA)


@cache
def _examples():
    with np.load(Path(__file__).with_name("suits.npz")) as stored:
        return {suit: stored[suit].astype(np.float32) / 255 for suit in stored.files}


def _ink(card):
    """How far each spot is from the card's own background, from 0 to 1."""
    paper = np.median(card.reshape(-1, 3), axis=0)
    distance = np.abs(card.astype(np.float32) - paper).max(2)
    return np.clip(distance / max(60.0, np.percentile(distance, 99.5)), 0, 1), paper


def suit_of(card):
    """Returns s, h, d or c, or None if it can't tell."""
    height, width = card.shape[:2]
    ink, paper = _ink(card)
    top, left, edge = round(height * .52), round(width * .3), max(1, round(width * .03))
    corner = ink[top:height - edge, left:width - edge]
    if corner.max() < .9:
        return None
    # Keep only the symbol itself, not specks from the card's edge.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        (corner > .4).astype(np.uint8))
    if count < 2:
        return None
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[biggest, cv2.CC_STAT_AREA] < .02 * height * width:
        return None
    # Grow by one spot to keep the symbol's soft edges.
    whole = cv2.dilate((labels == biggest).astype(np.uint8), np.ones((3, 3), np.uint8))
    symbol = np.where(whole > 0, corner, 0)
    strong = card[top:height - edge, left:width - edge][symbol > .85].astype(float)
    # Red ink keeps its red; black ink loses red, green and blue alike.
    lost = paper - strong.mean(0)
    suits = "hd" if lost[0] < .6 * lost[1] else "sc"
    drawn = shape(symbol)
    away = {suit: np.abs(_examples()[suit] - drawn).mean((1, 2)).min() for suit in suits}
    first, second = sorted(away, key=away.get)
    return first if away[second] - away[first] > TOO_CLOSE else None


def find_cards(picture):
    """Returns (x, y, width, height) for each face-up card, from left to right."""
    mask = np.abs(picture.astype(int) - IVORY).max(2) < 14
    outlines, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for outline in outlines:
        x, y, w, h = cv2.boundingRect(outline)
        # Card backs have an ivory rim, so also ask for a mostly plain face.
        if w >= 18 and 1.25 < h / w < 1.55 and mask[y:y + h, x:x + w].mean() > .6:
            found.append((x, y, w, h))
    return sorted(found)


def rank_picture(card):
    """The card's top-left corner, enlarged for the text reader."""
    height, width = card.shape[:2]
    ink, _ = _ink(card)
    part = ink[round(height * .02):round(height * .48), round(width * .04):round(width * .75)]
    rows, columns = np.where(part.max(1) > .5)[0], np.where(part.max(0) > .5)[0]
    if not len(rows):
        return None
    part = part[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
    scale = 34 / part.shape[0]
    part = cv2.resize(part, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    page = 255 - np.clip(part * 255, 0, 255).astype(np.uint8)
    page = cv2.copyMakeBorder(page, 7, 7, 16, 16, cv2.BORDER_CONSTANT, value=255)
    return cv2.cvtColor(page, cv2.COLOR_GRAY2BGR)


RANKS = {"10": "T", "1O": "T", "IO": "T", "lO": "T", "I0": "T", "l0": "T", "O": "Q", "0": "Q",
         **{rank: rank for rank in "23456789JQKA"}}


def rank_of(text):
    text = text.strip(" .,'`|")
    return RANKS.get(text) or RANKS.get(text.upper())
