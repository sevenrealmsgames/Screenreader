"""Captures a window or the screen on Windows.

Windows lets programs look at any window, so the choice is made in our own list.
"""

ENTIRE_SCREEN = "Entire screen"


class Desktop:
    """The few things we ask Windows itself."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ctypes, self._wintypes = ctypes, wintypes
        self._user, self._dwm = ctypes.windll.user32, ctypes.windll.dwmapi

    def list(self):
        """(title, handle) for the screen and every open window."""
        ctypes, wintypes = self._ctypes, self._wintypes
        found = [(ENTIRE_SCREEN, None)]
        ours = ctypes.windll.kernel32.GetCurrentProcessId()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(handle, _):
            length = self._user.GetWindowTextLengthW(wintypes.HWND(handle))
            if not length or not self._user.IsWindowVisible(wintypes.HWND(handle)):
                return True
            owner = wintypes.DWORD()
            self._user.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(owner))
            # Windows keeps some hidden app windows marked visible but "cloaked".
            cloaked = wintypes.DWORD()
            self._dwm.DwmGetWindowAttribute(
                wintypes.HWND(handle), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if owner.value != ours and not cloaked.value:
                title = ctypes.create_unicode_buffer(length + 1)
                self._user.GetWindowTextW(wintypes.HWND(handle), title, length + 1)
                found.append((title.value, handle))
            return True

        self._user.EnumWindows(each, 0)
        return found

    def grab(self, handle):
        from PIL import ImageGrab
        if handle is None:
            return ImageGrab.grab().convert("RGB")
        if self._user.IsIconic(self._wintypes.HWND(handle)):
            return None  # minimised, so there's nothing to see
        return ImageGrab.grab(window=handle).convert("RGB")


def ask_which(names):
    from PySide6.QtWidgets import QInputDialog
    name, chosen = QInputDialog.getItem(
        None, "Screen Recognition", "What should be shared?", names, 0, False)
    return name if chosen else None


class WindowsSource:
    """Works like PortalSource, but the callbacks run straight away."""

    def __init__(self, token, on_ready, on_stopped, desktop=None, pick=ask_which):
        self._desktop = desktop or Desktop()
        self._on_stopped = on_stopped
        self._open = False
        self._picture = None
        windows = self._desktop.list()
        names = [name for name, _ in windows]
        name = token if token in names else pick(names)
        if name is None:
            on_stopped("Nothing was shared.")
            return
        self._handle = dict(reversed(windows))[name]
        self._open = True
        on_ready(name)

    def latest(self):
        if not self._open:
            return None
        if self._handle not in [handle for _, handle in self._desktop.list()]:
            self.close()
            self._on_stopped("The shared window was closed.")
            return None
        try:
            self._picture = self._desktop.grab(self._handle) or self._picture
        except OSError:
            pass  # it can close or resize just as we look; the next look will tell
        return self._picture

    def close(self):
        self._open = False
        self._picture = None
