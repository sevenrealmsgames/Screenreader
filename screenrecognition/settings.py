"""Remembers choices between runs in a small JSON file."""

import json
import os
from pathlib import Path


class Settings:
    def __init__(self, path):
        self._path = Path(path)
        self._values = {}
        if self._path.exists():
            try:
                self._values = dict(json.loads(self._path.read_text(encoding="utf-8")))
            except (ValueError, TypeError):
                # Keep the damaged file so nothing is lost, and start fresh.
                os.replace(self._path, self._path.with_name("settings.damaged.json"))

    def get(self, name, default=None):
        return self._values.get(name, default)

    def set(self, name, value):
        if value is None:
            self._values.pop(name, None)
        else:
            self._values[name] = value
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Write to one side first, so a crash can't leave half a file.
        part = self._path.with_suffix(".part")
        part.write_text(json.dumps(self._values, indent=2), encoding="utf-8")
        os.replace(part, self._path)
