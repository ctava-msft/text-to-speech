#!/usr/bin/env python3
"""segment_audio.py — Split a training WAV into utterance-length clips for CNV."""
import re
import subprocess
from pathlib import Path

AUDIO = "recordings/jane/jane-training.wav"
OUT_DIR = Path("recordings/jane/segments")
DURATION = 600.0
MIN_SEG = 2.0
MAX_SEG = 20.0

OUT_DIR.mkdir(exist_ok=True)

result = subprocess.run(
    ["ffmpeg", "-i", AUDIO, "-af", "silencedetect=noise=-30dB:d=0.5", "-f", "null", "-"],
    capture_output=True, text=True,
)

starts = [float(m) for m in re.findall(r"silence_start: (\S+)", result.stderr)]
ends   = [float(m) for m in re.findall(r"silence_end: (\S+)", result.stderr)]

seg_starts = ends[:]
seg_ends   = starts[1:] + [DURATION]

segments = [(s, e) for s, e in zip(seg_starts, seg_ends) if MIN_SEG <= (e - s) <= MAX_SEG]
print(f"Found {len(segments)} segments between {MIN_SEG}s-{MAX_SEG}s")

for i, (s, e) in enumerate(segments):
    out = OUT_DIR / f"jane_{i+1:03d}.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", AUDIO, "-ss", str(s), "-to", str(e),
         "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", str(out)],
        capture_output=True,
    )
    print(f"  [{i+1:03d}] {s:.1f}s - {e:.1f}s  ({e-s:.1f}s)  -> {out.name}")

count = len(list(OUT_DIR.glob("*.wav")))
print(f"\nDone. {count} wav files in {OUT_DIR}")
print("Next: transcribe then zip for Foundry upload.")
