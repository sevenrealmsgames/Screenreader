"""Adds Screen Recognition to the Ubuntu app list and desktop.

Run once with:  .venv/bin/python -m screenrecognition.shortcut
"""

import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def shortcut_text(folder):
    return f"""[Desktop Entry]
Type=Application
Name=Screen Recognition
Comment=Reads your poker table and records finished hands
Exec="{folder}/.venv/bin/python" -m screenrecognition
Path={folder}
Icon={folder}/screenrecognition/icon.svg
Terminal=false
Categories=Utility;
StartupWMClass=screen-recognition
"""


def install():
    desktop = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True,
                             text=True, check=True).stdout.strip()
    for folder in (Path.home() / ".local/share/applications", Path(desktop)):
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "screen-recognition.desktop"
        path.write_text(shortcut_text(PROJECT), encoding="utf-8")
        path.chmod(0o755)
        print("Added", path)
    # Without this mark, Ubuntu shows the desktop icon but won't start it.
    subprocess.run(["gio", "set", str(path), "metadata::trusted", "true"], check=True)


if __name__ == "__main__":
    install()
