"""Captures a window or screen on Ubuntu.

Ubuntu doesn't let programs look at the screen by themselves. They have to ask
through its "portal", which shows the user a dialog to choose what to share.
Ubuntu then sends a live video of only that window or screen.
"""

import ctypes
import itertools
import struct
import threading

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import Gio, GLib, Gst, GstVideo  # noqa: E402
from PIL import Image  # noqa: E402

Gst.init(None)

PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"
SCREENS_AND_WINDOWS = 1 | 2
HIDE_CURSOR = 1
REMEMBER_UNTIL_REVOKED = 2


def sample_to_image(sample):
    """Turn one video picture into an ordinary image, without window padding."""
    caps = Gst.Caps.from_string("video/x-raw,format=RGBx")
    done = GstVideo.video_convert_sample(_drop_empty_crop(sample), caps, 2 * Gst.SECOND)
    shape = done.get_caps().get_structure(0)
    size = shape.get_value("width"), shape.get_value("height")
    buf = done.get_buffer()
    data = buf.extract_dup(0, buf.get_size())
    return Image.frombytes("RGB", size, data, "raw", "RGBX", size[0] * 4, 1)


class LatestPicture:
    """The newest picture from the video, converted only when it's a new one."""

    def __init__(self, sink):
        self._sink = sink
        self._sample = None  # kept, so its address can't be reused by a new one
        self._image = None
        self._lock = threading.Lock()  # the window and the recorder both ask

    def get(self):
        with self._lock:
            sample = self._sink.get_property("last-sample")
            if sample is not None and (
                    self._sample is None or hash(sample) != hash(self._sample)):
                self._image = sample_to_image(sample)
                self._sample = sample
            return self._image


def _drop_empty_crop(sample):
    """Live video marks "no padding to remove" as a 0 by 0 crop, which the
    converter would take literally and fail on. Remove that mark."""
    kind = GstVideo.video_crop_meta_api_get_type()
    buf = sample.get_buffer()
    crop = buf.get_meta(kind)
    # GstVideoCropMeta is a 16-byte header, then x, y, width and height.
    # Python can't read those fields by name.
    if crop is None or all(struct.unpack("2I", ctypes.string_at(hash(crop) + 24, 8))):
        return sample
    copy = buf.copy_region(
        Gst.BufferCopyFlags.MEMORY | Gst.BufferCopyFlags.META, 0, buf.get_size())
    copy.remove_meta(copy.get_meta(kind))
    return Gst.Sample.new(copy, sample.get_caps(), None, None)


def read_options(restore_token):
    options = {
        "types": GLib.Variant("u", SCREENS_AND_WINDOWS),
        "multiple": GLib.Variant("b", False),
        "cursor_mode": GLib.Variant("u", HIDE_CURSOR),
        "persist_mode": GLib.Variant("u", REMEMBER_UNTIL_REVOKED),
    }
    if restore_token:
        options["restore_token"] = GLib.Variant("s", restore_token)
    return options


class PortalSource:
    """A live view of what the user chose to share.

    The callbacks run on a background thread:
      on_ready(restore_token)  sharing started; the token skips the dialog next time
      on_stopped(message)      sharing ended, or never started
    """

    _numbers = itertools.count(1)

    def __init__(self, restore_token, on_ready, on_stopped):
        self._token = restore_token
        self._on_ready = on_ready
        self._on_stopped = on_stopped
        self._session = None
        self._pipeline = None
        self._picture = None
        self._finished = False
        self._context = GLib.MainContext.new()
        self._loop = GLib.MainLoop.new(self._context, False)
        threading.Thread(target=self._run, daemon=True).start()

    # --- used by the rest of the program

    def latest(self):
        picture = self._picture
        return picture.get() if picture else None

    def close(self):
        self._context.invoke_full(GLib.PRIORITY_DEFAULT, self._finish, None)

    # --- everything below runs on the background thread

    def _run(self):
        self._context.push_thread_default()
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            self._request("CreateSession", "(a{sv})", [], {
                "session_handle_token": GLib.Variant("s", self._new_name()),
            }, self._created)
            self._loop.run()
        except GLib.Error as error:
            self._finish(f"Ubuntu's screen sharing isn't available: {error.message}")
        finally:
            self._context.pop_thread_default()

    def _new_name(self):
        return f"screenrecognition{next(self._numbers)}"

    def _request(self, method, signature, args, options, then):
        """Ask the portal for something; `then(results)` runs once it answers."""
        name = self._new_name()
        me = self._bus.get_unique_name()[1:].replace(".", "_")
        path = f"/org/freedesktop/portal/desktop/request/{me}/{name}"
        watching = []

        def answered(_bus, _sender, _path, _iface, _signal, params):
            self._bus.signal_unsubscribe(watching[0])
            code, results = params.unpack()
            if self._finished:
                return
            if code != 0:
                self._finish("Nothing was shared." if code == 1
                             else "Ubuntu couldn't start sharing. Please try again.")
                return
            try:
                then(results)
            except GLib.Error as error:
                self._finish(f"Sharing failed: {error.message}")

        # Listen before asking, so a fast answer can't be missed.
        watching.append(self._bus.signal_subscribe(
            PORTAL, "org.freedesktop.portal.Request", "Response", path, None,
            Gio.DBusSignalFlags.NONE, answered))
        options = dict(options, handle_token=GLib.Variant("s", name))
        self._call(method, GLib.Variant(signature, (*args, options)))

    def _call(self, method, params):
        return self._bus.call_sync(
            PORTAL, PORTAL_PATH, SCREENCAST, method, params, None,
            Gio.DBusCallFlags.NONE, -1, None)

    def _created(self, results):
        self._session = results["session_handle"]
        self._bus.signal_subscribe(
            PORTAL, "org.freedesktop.portal.Session", "Closed", self._session, None,
            Gio.DBusSignalFlags.NONE,
            lambda *_: self._finish("Sharing was stopped."))
        self._request("SelectSources", "(oa{sv})", [self._session],
                      read_options(self._token), self._selected)

    def _selected(self, _results):
        self._request("Start", "(osa{sv})", [self._session, ""], {}, self._started)

    def _started(self, results):
        node = results["streams"][0][0]
        reply, fds = self._bus.call_with_unix_fd_list_sync(
            PORTAL, PORTAL_PATH, SCREENCAST, "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (self._session, {})), None,
            Gio.DBusCallFlags.NONE, -1, None, None)
        fd = fds.get(reply.unpack()[0])
        self._pipeline = Gst.parse_launch(
            f"pipewiresrc fd={fd} path={node} do-timestamp=true ! video/x-raw ! "
            "appsink name=sink sync=false max-buffers=1 drop=true")
        bus = self._pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._broke)
        bus.connect("message::eos", lambda *_: self._finish("Sharing was stopped."))
        self._picture = LatestPicture(self._pipeline.get_by_name("sink"))
        self._pipeline.set_state(Gst.State.PLAYING)
        self._on_ready(results.get("restore_token"))

    def _broke(self, _bus, message):
        self._finish(f"Sharing stopped: {message.parse_error()[0].message}")

    def _finish(self, message):
        if self._finished:
            return False
        self._finished = True
        self._picture = None
        if self._pipeline:
            self._pipeline.set_state(Gst.State.NULL)
        if self._session:
            try:
                self._bus.call_sync(
                    PORTAL, self._session, "org.freedesktop.portal.Session", "Close",
                    None, None, Gio.DBusCallFlags.NONE, 2000, None)
            except GLib.Error:
                pass  # already closed
        self._loop.quit()
        if message:
            self._on_stopped(message)
        return False
