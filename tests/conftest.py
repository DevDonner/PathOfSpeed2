import os

# Run Qt without a display, so UI tests work headless and don't pop windows over the game.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
