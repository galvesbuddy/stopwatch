"""Run with the project interpreter to produce dist/Stopwatch/Stopwatch.exe."""

from pathlib import Path
from subprocess import run
import sys

from PySide6.QtWidgets import QApplication

from ui.widgets import app_icon


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    app = QApplication(["build", "-platform", "offscreen"])
    icon = root / "build" / "stopwatch.ico"
    icon.parent.mkdir(exist_ok=True)
    if not app_icon().pixmap(256, 256).save(str(icon), "ICO"):
        raise RuntimeError("Could not create the executable icon")
    run([sys.executable, "-m", "PyInstaller", "--windowed", "--onedir",
         "--name", "Stopwatch", "--icon", str(icon), "--log-level", "WARN",
         "--version-file", "version.txt", "main.py"], cwd=root, check=True)
