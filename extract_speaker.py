#!/usr/bin/env python3
"""
extract_speaker.py — Extract a single speaker's audio segments from a meeting recording.

Uses pyannote-audio for speaker diarization then ffmpeg to cut and merge segments.
Outputs a single merged WAV file suitable for Azure Personal Voice training.

Usage:
    python extract_speaker.py <input_video_or_audio> \
        --speaker 0 \
        --output recordings/jane/jane-extracted.wav \
        --hf-token <huggingface_token>

    # Quick manual trim (no diarization) — use if you know the start/end time:
    python extract_speaker.py <input_video_or_audio> \
        --manual-start 0 --manual-end 600 \
        --output recordings/jane/jane-first-10min.wav
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def check_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        print(
            "ERROR: ffmpeg not found on PATH.\n"
            "  Windows: winget install FFmpeg\n"
            "  macOS:   brew install ffmpeg\n"
            "  Linux:   sudo apt install ffmpeg",
            file=sys.stderr,
        )
        sys.exit(1)


def extract_wav(input_path: str, output_wav: str, start: float = 0, end: float | None = None) -> None:
    """Extract audio from a video/audio file to 16kHz mono WAV via ffmpeg."""
    cmd = ["ffmpeg", "-y", "-i", input_path]
    if start:
        cmd += ["-ss", str(start)]
    if end is not None:
        cmd += ["-to", str(end)]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", output_wav]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ffmpeg error:\n{result.stderr}", file=sys.stderr)
        sys.exit(1)


def manual_trim(input_path: str, output_path: str, start: float, end: float) -> None:
    """Trim a known time range directly — no diarization needed."""
    print(f"Trimming {start}s–{end}s from {input_path} ...")
    extract_wav(input_path, output_path, start=start, end=end)
    print(f"Wrote: {output_path}")


def diarize_and_extract(
    input_path: str,
    output_path: str,
    target_speaker_index: int,
    hf_token: str,
) -> None:
    """Run pyannote speaker diarization and extract segments for the target speaker."""
    try:
        from pyannote.audio import Pipeline
    except ImportError:
        print(
            "ERROR: pyannote.audio is not installed.\n"
            "Run: pip install pyannote-audio",
            file=sys.stderr,
        )
        sys.exit(1)

    print("Loading diarization pipeline (first run downloads model weights) ...")
    pipeline = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-3.1",
        use_auth_token=hf_token,
    )

    print(f"Running diarization on {input_path} ...")
    diarization = pipeline(input_path)

    # Collect all speakers and their total speaking time
    speaker_time: dict[str, float] = {}
    for turn, _, speaker in diarization.itertracks(yield_label=True):
        speaker_time[speaker] = speaker_time.get(speaker, 0) + (turn.end - turn.start)

    # Sort speakers by total speaking time (most → least)
    ranked = sorted(speaker_time.items(), key=lambda x: x[1], reverse=True)
    print("\nSpeaker summary (ranked by speaking time):")
    for i, (spk, secs) in enumerate(ranked):
        print(f"  [{i}] {spk}: {secs:.1f}s ({secs/60:.1f} min)")

    if target_speaker_index >= len(ranked):
        print(
            f"ERROR: --speaker {target_speaker_index} is out of range "
            f"(only {len(ranked)} speakers found).",
            file=sys.stderr,
        )
        sys.exit(1)

    target_label = ranked[target_speaker_index][0]
    print(f"\nExtracting speaker [{target_speaker_index}]: {target_label}")

    segments = [
        (turn.start, turn.end)
        for turn, _, speaker in diarization.itertracks(yield_label=True)
        if speaker == target_label
    ]
    print(f"Found {len(segments)} segments totalling {sum(e-s for s,e in segments):.1f}s")

    # Extract each segment to a temp WAV then concatenate
    with tempfile.TemporaryDirectory() as tmpdir:
        segment_files = []
        concat_list = Path(tmpdir) / "concat.txt"

        for i, (start, end) in enumerate(segments):
            seg_path = str(Path(tmpdir) / f"seg_{i:04d}.wav")
            extract_wav(input_path, seg_path, start=start, end=end)
            segment_files.append(seg_path)

        # Write ffmpeg concat manifest
        with concat_list.open("w") as f:
            for seg in segment_files:
                f.write(f"file '{seg}'\n")

        # Concatenate all segments
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list),
            "-ar", "16000", "-ac", "1", "-sample_fmt", "s16",
            output_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"ffmpeg concat error:\n{result.stderr}", file=sys.stderr)
            sys.exit(1)

    print(f"\nWrote: {output_path}")
    print("Next step: run transcription and dataset build — see jane-personal-voice.md")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract a single speaker's audio from a meeting recording."
    )
    parser.add_argument("input", help="Path to the MP4 (or audio) file")
    parser.add_argument(
        "--output", "-o",
        default="recordings/jane/jane-extracted.wav",
        help="Output WAV path (default: recordings/jane/jane-extracted.wav)",
    )

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--speaker", type=int, default=0, metavar="INDEX",
        help="Speaker index ranked by speaking time, 0=most (default: 0). Requires --hf-token.",
    )
    mode.add_argument(
        "--manual-end", type=float, metavar="SECONDS",
        help="Manual trim mode: end time in seconds. Pair with --manual-start.",
    )

    parser.add_argument(
        "--manual-start", type=float, default=0.0, metavar="SECONDS",
        help="Manual trim mode: start time in seconds (default: 0).",
    )
    parser.add_argument(
        "--hf-token", default=os.getenv("HF_TOKEN"),
        help="HuggingFace token for pyannote model download. Or set HF_TOKEN env var.",
    )
    args = parser.parse_args()

    check_ffmpeg()

    if not Path(args.input).exists():
        print(f"ERROR: File not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    if args.manual_end is not None:
        manual_trim(args.input, args.output, args.manual_start, args.manual_end)
    else:
        if not args.hf_token:
            print(
                "ERROR: --hf-token is required for diarization mode.\n"
                "Get a free token at https://huggingface.co/settings/tokens\n"
                "Then accept the model terms at https://huggingface.co/pyannote/speaker-diarization-3.1\n\n"
                "Or use manual trim mode if you know jane's speaking window:\n"
                "  python extract_speaker.py <file> --manual-start 0 --manual-end 600 --output recordings/jane/jane-first-10min.wav",
                file=sys.stderr,
            )
            sys.exit(1)
        diarize_and_extract(args.input, args.output, args.speaker, args.hf_token)


if __name__ == "__main__":
    main()
