from PIL import Image

from screenrecognition.frames import crop


def test_crop_takes_the_drawn_part_of_the_picture():
    img = Image.new("RGB", (200, 100), "black")
    img.paste("red", (50, 25, 100, 50))
    part = crop(img, (0.25, 0.25, 0.5, 0.5))
    assert part.size == (50, 25)
    assert part.getcolors() == [(50 * 25, (255, 0, 0))]


def test_no_box_keeps_the_whole_picture():
    assert crop(Image.new("RGB", (1600, 900)), None).size == (1600, 900)


def test_box_drawn_backwards_and_off_the_edge_still_works():
    assert crop(Image.new("RGB", (200, 100)), (1.3, 0.5, 0.5, -0.2)).size == (100, 50)
