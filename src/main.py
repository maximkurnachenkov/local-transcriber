"""Точка входа приложения."""

from __future__ import annotations

import argparse
import logging
import sys
import tkinter as tk
from pathlib import Path

from src.logging_setup import configure_logging
from src.transcription import prepare_windows_dlls
from src.ui import TranscriberApp


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Локальный транскрибатор аудио")
    parser.add_argument("file", nargs="?", type=Path, help="аудио- или видеофайл")
    return parser.parse_args()


def main() -> int:
    configure_logging()
    logging.info("Application started. Python: %s", sys.version.replace("\n", " "))
    prepare_windows_dlls()
    args = parse_args()
    if args.file and not args.file.is_file():
        logging.warning("File does not exist: %s", args.file)
    root = tk.Tk()
    TranscriberApp(root, args.file)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
