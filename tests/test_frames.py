from PIL import Image, ImageDraw

from screenrecognition.frames import crop, has_changed


def table(pot="120", size=(1600, 900)):
    img = Image.new("RGB", size, (20, 90, 50))
    ImageDraw.Draw(img).text((780, 400), pot, fill="white", font_size=24)
    return img


def test_crop_takes_the_drawn_part_of_the_picture():
    img = Image.new("RGB", (200, 100), "black")
    img.paste("red", (50, 25, 100, 50))
    part = crop(img, (0.25, 0.25, 0.5, 0.5))
    assert part.size == (50, 25)
    assert part.getcolors() == [(50 * 25, (255, 0, 0))]


def test_no_box_keeps_the_whole_picture():
    assert crop(table(), None).size == (1600, 900)


def test_box_drawn_backwards_and_off_the_edge_still_works():
    assert crop(Image.new("RGB", (200, 100)), (1.3, 0.5, 0.5, -0.2)).size == (100, 50)


def test_first_picture_counts_as_a_change():
    assert has_changed(None, table())


def test_same_table_is_not_a_change():
    assert not has_changed(table(), table())


def test_small_pot_number_changing_is_noticed():
    assert has_changed(table("120"), table("170"))


def test_faint_flicker_is_ignored():
    brighter = table().point(lambda v: min(255, v + 4))
    assert not has_changed(table(), brighter)


def test_resized_window_is_a_change():
    assert has_changed(table(), table(size=(1500, 900)))
