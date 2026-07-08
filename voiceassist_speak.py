#!/usr/bin/env python3
"""Windows-friendly entrypoint that speaks the contents of speak.txt."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def application_home() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def ensure_default_files(app_dir: Path) -> None:
    speak_file = app_dir / "speak.txt"
    output_dir = app_dir / "output"

    output_dir.mkdir(parents=True, exist_ok=True)
    if not speak_file.exists():
        speak_file.write_text("say something\n", encoding="utf-8")


def main() -> int:
    app_dir = application_home()
    os.chdir(app_dir)
    ensure_default_files(app_dir)

    from cli import main as cli_main

    return cli_main([
        "synthesize",
        "--input-file",
        "speak.txt",
        "--output",
        "output/speak.wav",
        "--play",
    ])


if __name__ == "__main__":
    raise SystemExit(main())
