#!/usr/bin/env python3
"""
transcribe.py — Convert audio files to text using OpenAI Whisper.

See CONSTITUTION.md and SPECIFICATION.md for project guidelines.
"""

import argparse
import json
import os
import sys
import shutil


def check_ffmpeg():
    """Verify FFmpeg is installed and on PATH."""
    if shutil.which("ffmpeg") is None:
        print(
            "ERROR: FFmpeg not found on PATH.\n"
            "Install it:\n"
            "  Windows : winget install FFmpeg\n"
            "  macOS   : brew install ffmpeg\n"
            "  Linux   : sudo apt install ffmpeg",
            file=sys.stderr,
        )
        sys.exit(1)


def parse_args(argv=None):
    """Parse command-line arguments per the specification."""
    parser = argparse.ArgumentParser(
        description="Transcribe an audio file to text using OpenAI Whisper."
    )
    parser.add_argument(
        "audio_file",
        help="Path to the audio file to transcribe.",
    )
    parser.add_argument(
        "--model",
        default="base",
        choices=["tiny", "base", "small", "medium", "large"],
        help="Whisper model size (default: base).",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="ISO 639-1 language code (e.g. 'en'). Auto-detect if omitted.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output file path. Defaults to output/<stem>.txt.",
    )
    parser.add_argument(
        "--format",
        default="txt",
        choices=["txt", "srt", "vtt", "json"],
        dest="out_format",
        help="Output format (default: txt).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print detailed progress to stderr.",
    )
    return parser.parse_args(argv)


def log(msg, verbose=True):
    """Print a message to stderr when verbose is enabled."""
    if verbose:
        print(f"[transcribe] {msg}", file=sys.stderr)


# ---------- Output formatters ---------- #

def format_txt(result):
    """Plain text: one segment per line."""
    return "\n".join(seg["text"].strip() for seg in result["segments"])


def format_srt(result):
    """SubRip subtitle format."""
    lines = []
    for i, seg in enumerate(result["segments"], start=1):
        start = _ts(seg["start"])
        end = _ts(seg["end"])
        lines.append(f"{i}")
        lines.append(f"{start} --> {end}")
        lines.append(seg["text"].strip())
        lines.append("")
    return "\n".join(lines)


def format_vtt(result):
    """WebVTT subtitle format."""
    lines = ["WEBVTT", ""]
    for seg in result["segments"]:
        start = _ts(seg["start"], vtt=True)
        end = _ts(seg["end"], vtt=True)
        lines.append(f"{start} --> {end}")
        lines.append(seg["text"].strip())
        lines.append("")
    return "\n".join(lines)


def format_json(result):
    """Full result as indented JSON."""
    return json.dumps(result, indent=2, ensure_ascii=False)


def _ts(seconds, vtt=False):
    """Convert seconds to SRT/VTT timestamp string."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


FORMATTERS = {
    "txt": format_txt,
    "srt": format_srt,
    "vtt": format_vtt,
    "json": format_json,
}


# ---------- Main ---------- #

def main():
    args = parse_args()

    # --- Validate input file ---
    if not os.path.isfile(args.audio_file):
        print(f"ERROR: File not found: {args.audio_file}", file=sys.stderr)
        sys.exit(2)

    supported_exts = {".m4a", ".mp3", ".wav", ".flac", ".ogg", ".wma", ".webm", ".mp4"}
    ext = os.path.splitext(args.audio_file)[1].lower()
    if ext not in supported_exts:
        print(
            f"ERROR: Unsupported format '{ext}'. "
            f"Supported: {', '.join(sorted(supported_exts))}",
            file=sys.stderr,
        )
        sys.exit(3)

    check_ffmpeg()

    # --- Load Whisper (import here so --help is fast) ---
    log("Loading Whisper library...", args.verbose)
    try:
        import whisper  # noqa: E402
    except ImportError:
        print(
            "ERROR: openai-whisper is not installed.\n"
            "Run: pip install openai-whisper",
            file=sys.stderr,
        )
        sys.exit(1)

    log(f"Loading model '{args.model}'...", args.verbose)
    try:
        model = whisper.load_model(args.model)
    except Exception as exc:
        print(f"ERROR: Failed to load model '{args.model}': {exc}", file=sys.stderr)
        sys.exit(4)

    # --- Transcribe ---
    log(f"Transcribing: {args.audio_file}", args.verbose)
    transcribe_opts = {}
    if args.language:
        transcribe_opts["language"] = args.language
    if args.verbose:
        transcribe_opts["verbose"] = True

    try:
        result = model.transcribe(args.audio_file, **transcribe_opts)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print(f"ERROR: Transcription failed: {exc}", file=sys.stderr)
        sys.exit(1)

    # --- Format output ---
    formatter = FORMATTERS[args.out_format]
    text = formatter(result)

    # --- Determine output path ---
    if args.output:
        out_path = args.output
    else:
        stem = os.path.splitext(os.path.basename(args.audio_file))[0]
        out_dir = os.path.join(os.path.dirname(args.audio_file) or ".", "output")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"{stem}.{args.out_format}")

    # --- Write ---
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
        f.write("\n")

    log(f"Transcript written to: {out_path}", args.verbose)
    print(out_path)


if __name__ == "__main__":
    main()
