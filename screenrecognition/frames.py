"""Small helpers for pictures of the table."""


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
