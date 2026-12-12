import sys

import pytest

if sys.platform != "linux":
    pytest.skip("Ubuntu only", allow_module_level=True)

from gi.repository import Gio, GLib

from screenrecognition.shortcut import shortcut_text


def test_shortcut_works_from_a_folder_with_spaces(tmp_path):
    folder = tmp_path / "My Programs"
    python = folder / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\n")
    python.chmod(0o755)
    entry = GLib.KeyFile()
    text = shortcut_text(folder)
    entry.load_from_data(text, len(text.encode()), GLib.KeyFileFlags.NONE)
    info = Gio.DesktopAppInfo.new_from_keyfile(entry)
    assert info.get_name() == "Screen Recognition"
    ok, argv = GLib.shell_parse_argv(info.get_commandline())
    assert argv == [str(python), "-m", "screenrecognition"]
    assert info.get_string("Path") == str(folder)
