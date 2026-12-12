"""Live pictures of whatever the user chose to share."""

import sys


def open_source(restore_token, on_ready, on_stopped):
    """Start sharing. See PortalSource for what the callbacks receive."""
    if sys.platform == "linux":
        from .portal import PortalSource
        return PortalSource(restore_token, on_ready, on_stopped)
    if sys.platform == "win32":
        from .windows import WindowsSource
        return WindowsSource(restore_token, on_ready, on_stopped)
    raise NotImplementedError("Screen Recognition works on Ubuntu and Windows only.")
