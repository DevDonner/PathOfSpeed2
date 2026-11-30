"""Build PathOfSpeed2.exe, its installer and the portable ZIP.

    pip install -r requirements.txt pyinstaller
    winget install JRSoftware.InnoSetup        (for the installer)
    python packaging/build.py

Output, in dist/:
  PathOfSpeed2/                          the program folder (PathOfSpeed2.exe + its files)
  PathOfSpeed2-v<version>-Setup.exe      installer (skipped if Inno Setup 6 isn't installed)
  PathOfSpeed2-v<version>-windows.zip    portable copy: settings in a state/ folder beside the exe

Attach the Setup and the ZIP to the GitHub release. Neither adds anything to Windows startup.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "packaging"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
NAME = "PathOfSpeed2"


def version() -> str:
    text = (ROOT / "overlay" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text)[1]


def version_file(ver: str) -> Path:
    """Windows file properties (Details tab) for the exe."""
    nums = (ver.split(".") + ["0", "0", "0"])[:4]
    tup = ", ".join(n if n.isdigit() else "0" for n in nums)
    path = BUILD / "version_info.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({tup}), prodvers=({tup}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'DevDonner'),
      StringStruct('FileDescription', 'PathOfSpeed2 - Path of Exile 2 campaign speedrun overlay'),
      StringStruct('FileVersion', '{ver}'),
      StringStruct('InternalName', '{NAME}'),
      StringStruct('LegalCopyright', 'MIT License, Copyright (c) 2026 DevDonner'),
      StringStruct('OriginalFilename', '{NAME}.exe'),
      StringStruct('ProductName', '{NAME}'),
      StringStruct('ProductVersion', '{ver}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", encoding="utf-8")
    return path


PORTABLE_NOTE = (
    "This folder holds PathOfSpeed2's settings for this portable copy.\r\n\r\n"
    "Because this folder exists, PathOfSpeed2 keeps its settings here instead of in\r\n"
    "%APPDATA%\\PathOfSpeed2. Delete the folder to use that location instead.\r\n"
)


def find_iscc() -> Path | None:
    candidates = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
                  Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
                  Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe"]
    for p in candidates:
        if p.is_file():
            return p
    found = shutil.which("ISCC")
    return Path(found) if found else None


def main() -> int:
    ver = version()
    shutil.rmtree(DIST / NAME, ignore_errors=True)
    cmd = [
        sys.executable, "-m", "PyInstaller", str(PKG / f"{NAME}.py"),
        "--name", NAME,
        "--onedir",                 # a folder, not a self-extracting single file: starts faster
        "--windowed",               # no console window
        "--noconfirm", "--clean",
        "--icon", str(PKG / "icon.ico"),
        "--version-file", str(version_file(ver)),
        "--paths", str(ROOT),
        "--distpath", str(DIST), "--workpath", str(BUILD), "--specpath", str(BUILD),
        # Qt parts the overlay never uses (keeps the download small)
        *[a for m in ("PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
                      "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtNetwork",
                      "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization", "tkinter",
                      "pytest") for a in ("--exclude-module", m)],
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)

    out = DIST / NAME
    # Editable guide data and the docs sit beside the exe, not hidden inside it.
    shutil.copytree(ROOT / "data", out / "data", dirs_exist_ok=True)
    for f in ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / f, out / f)

    shutil.rmtree(out / "state", ignore_errors=True)    # never ship anyone's settings

    # Portable ZIP: ships an empty state/ folder, which makes that copy keep its settings beside itself.
    zip_path = DIST / f"{NAME}-v{ver}-windows.zip"
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file():
                z.write(f, Path(NAME) / f.relative_to(out))
        z.writestr(f"{NAME}/state/README.txt", PORTABLE_NOTE)
    print(f"\nbuilt {out / (NAME + '.exe')}\nzip   {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)")

    iscc = find_iscc()
    if iscc is None:
        print("Inno Setup 6 not found, so no installer was built (winget install JRSoftware.InnoSetup)")
        return 0
    subprocess.run([str(iscc), "/Q", f"/DAppVersion={ver}", f"/DSourceDir={out}", f"/DOutputDir={DIST}",
                    str(PKG / "installer.iss")], check=True, cwd=PKG)
    setup = DIST / f"{NAME}-v{ver}-Setup.exe"
    print(f"setup {setup} ({setup.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
