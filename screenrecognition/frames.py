"""Small helpers for pictures of the table."""

from PIL import ImageChops

# How much lighter or darker a spot must get (0-255) to count as a change.
CHANGE_LEVEL = 25


def crop(image, box):
    """Cut out `box`, given as (left, top, right, bottom) fractions from 0 to 1.

    Fractions keep the box in place when the window is resized.
    """
    if box is None:
        return image
    x1, x2 = sorted(min(1.0, max(0.0, v)) for v in (box[0], box[2]))
    y1, y2 = sorted(min(1.0, max(0.0, v)) for v in (box[1], box[3]))
    w, h = image.size
    left, top = min(w - 1, round(x1 * w)), min(h - 1, round(y1 * h))
    right, bottom = max(left + 1, round(x2 * w)), max(top + 1, round(y2 * h))
    return image.crop((left, top, right, bottom))


def has_changed(before, after):
    if before is None or before.size != after.size:
        return True
    # Shrinking smooths out noise but still shows a single changed digit.
    a, b = (img.convert("L").reduce(3) for img in (before, after))
    return ImageChops.difference(a, b).getextrema()[1] > CHANGE_LEVEL
