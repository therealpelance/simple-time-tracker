#!/usr/bin/env python3
"""Build a windowed Time Tracker app that opens without a terminal."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist" / "TimeTracker"


def main() -> None:
    subprocess.check_call(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(ROOT / "time_tracker.spec")],
        cwd=ROOT,
    )
    executable = DIST / executable_name()
    if not executable.exists():
        raise SystemExit(f"Build finished, but {executable} was not created.")
    if os.name != "nt":
        executable.chmod(executable.stat().st_mode | stat.S_IEXEC)
        write_linux_launcher(executable)
    print(f"Standalone app: {executable}")


def executable_name() -> str:
    return "TimeTracker.exe" if os.name == "nt" else "TimeTracker"


def write_linux_launcher(executable: Path) -> None:
    launcher = DIST / "Time Tracker.desktop"
    launcher.write_text(
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Name=Time Tracker",
                "Comment=Track tasks without a browser or terminal",
                f"Exec={executable}",
                "Terminal=false",
                "Categories=Utility;",
                "",
            ]
        ),
        encoding="utf-8",
    )
    launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)

    if sys.platform.startswith("linux"):
        applications = Path.home() / ".local" / "share" / "applications"
        applications.mkdir(parents=True, exist_ok=True)
        installed = applications / "time-tracker.desktop"
        shutil.copyfile(launcher, installed)
        installed.chmod(installed.stat().st_mode | stat.S_IEXEC)


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
