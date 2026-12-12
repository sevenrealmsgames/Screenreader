"""Checks the Ubuntu capture code on real GStreamer pictures. Skipped on Windows."""

import ctypes
import struct
import sys

import pytest

if sys.platform != "linux":
    pytest.skip("Ubuntu only", allow_module_level=True)

from screenrecognition.capture.portal import (Gst, GstVideo, LatestPicture, read_options,
                                              sample_to_image)


def sample(colour_at, size, crop=None):
    w, h = size
    data = b"".join(bytes(colour_at(x, y)) for y in range(h) for x in range(w))
    buf = Gst.Buffer.new_wrapped(data)
    if crop:
        # Python can't set these fields directly, so write them where
        # GstVideoCropMeta keeps them: after the 16-byte GstMeta header.
        meta = buf.add_meta(GstVideo.VideoCropMeta.get_info(), None)
        ctypes.memmove(hash(meta) + 16, struct.pack("4I", *crop), 16)
    caps = Gst.Caps.from_string(
        f"video/x-raw,format=BGRx,width={w},height={h},framerate=0/1")
    return Gst.Sample.new(buf, caps, None, None)


def test_colours_come_out_the_right_way_round():
    img = sample_to_image(sample(lambda x, y: (10, 20, 200, 0), (6, 4)))
    assert img.mode == "RGB" and img.size == (6, 4)
    assert img.getpixel((3, 2)) == (200, 20, 10)


def test_odd_widths_are_not_skewed():
    img = sample_to_image(sample(lambda x, y: (0, 0, 255 if x == 2 else 0, 0), (5, 4)))
    assert [img.getpixel((2, y))[0] for y in range(4)] == [255] * 4


def test_blank_space_ubuntu_adds_around_a_window_is_removed():
    inside = lambda x, y: (0, 0, 255, 0) if 2 <= x < 8 and 1 <= y < 5 else (0, 0, 0, 0)
    img = sample_to_image(sample(inside, (12, 8), crop=(2, 1, 6, 4)))
    assert img.size == (6, 4)
    assert img.getcolors() == [(24, (255, 0, 0))]


def test_empty_crop_means_keep_the_whole_picture():
    img = sample_to_image(sample(lambda x, y: (0, 0, 255, 0), (6, 4), crop=(0, 0, 0, 0)))
    assert img.size == (6, 4)
    assert img.getcolors() == [(24, (255, 0, 0))]


def test_old_choice_is_offered_again_only_when_there_is_one():
    assert "restore_token" not in read_options(None)
    assert read_options("abc")["restore_token"].get_string() == "abc"


def test_a_still_screen_is_converted_only_once():
    class Video:
        """Stands in for the end of the video pipeline."""
        now = None

        def get_property(self, name):
            assert name == "last-sample"
            return self.now

    video = Video()
    picture = LatestPicture(video)
    assert picture.get() is None
    video.now = sample(lambda x, y: (0, 0, 255, 0), (6, 4))
    first = picture.get()
    assert picture.get() is first
    video.now = sample(lambda x, y: (255, 0, 0, 0), (6, 4))
    assert picture.get().getpixel((0, 0)) == (0, 0, 255)
