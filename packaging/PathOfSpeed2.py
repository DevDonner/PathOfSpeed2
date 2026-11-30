"""Entry point for the packaged PathOfSpeed2.exe (PyInstaller can't start from a package's __main__)."""

import sys

from overlay.app import main

sys.exit(main())
