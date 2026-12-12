import os

# Tests draw their windows in memory, never on your screen.
os.environ["QT_QPA_PLATFORM"] = "offscreen"
