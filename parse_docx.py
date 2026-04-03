#!/usr/bin/env python3
"""Extract text from a Word document to use as a VoiceAssist talk track."""

import argparse
from pathlib import Path

import docx


def extract_text(docx_path: Path) -> str:
    document = docx.Document(str(docx_path))
    return "\n".join(p.text.strip() for p in document.paragraphs if p.text.strip())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract plain text from .docx")
    parser.add_argument("docx_file", help="Path to .docx file")
    parser.add_argument("--output", help="Optional output text path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    path = Path(args.docx_file)
    if not path.exists() or path.suffix.lower() != ".docx":
        raise SystemExit("Input must be an existing .docx file")

    text = extract_text(path)
    output_path = Path(args.output) if args.output else path.with_suffix(".txt")
    output_path.write_text(text + "\n", encoding="utf-8")
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
