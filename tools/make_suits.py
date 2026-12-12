"""Draws ♠♥♦♣ in this PC's fonts and keeps the distinct shapes as examples.

Writes screenrecognition/table/suits.npz. Only needed to add new fonts.
"""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from screenrecognition.table.cards import shape

OUT = Path(__file__).parent.parent / "screenrecognition/table/suits.npz"
fonts = subprocess.run(["fc-list", ":charset=2660 2663 2665 2666", "file"],
                       capture_output=True, text=True, check=True).stdout
examples = {}
for suit, symbol in zip("shdc", "♠♥♦♣"):
    kept = []
    for path in sorted(line.split(":")[0] for line in fonts.splitlines()):
        # A small size too, because blurred edges change the shape.
        for size in (200, 28, 16):
            try:
                font = ImageFont.truetype(path, size)
            except OSError:
                continue
            image = Image.new("L", (400, 400))
            ImageDraw.Draw(image).text((200, 200), symbol, fill=255, anchor="mm", font=font)
            drawn = shape(np.asarray(image) / 255)
            if all(np.abs(drawn - other).mean() > 0.03 for other in kept):
                kept.append(drawn)
    examples[suit] = np.round(np.array(kept) * 255).astype(np.uint8)
    print(suit, len(kept))
np.savez_compressed(OUT, **examples)
