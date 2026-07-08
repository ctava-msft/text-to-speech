#!/usr/bin/env python3
"""voiceassist CLI: consent-aware Azure Speech synthesis and dataset prep."""

import argparse
import json
import os
import re
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

EXIT_SUCCESS = 0
EXIT_USAGE_ERROR = 2
EXIT_AUTH_CONFIG_ERROR = 3
EXIT_SYNTHESIS_NETWORK_ERROR = 4

PRESETS = {
    "meeting": {
        "rate": "-8%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "style": "chat",
    },
    "whisper": {
        "rate": "-15%",
        "pitch": "-2st",
        "volume": "-20%",
        "style": "whispering",
    },
    "announcement": {
        "rate": "+3%",
        "pitch": "+0Hz",
        "volume": "+5%",
        "style": "customerservice",
    },
}


def default_config_path() -> Path:
    return Path.cwd() / ".voiceassist" / "config.json"


def load_config(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_config(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def get_speech_settings(config: dict) -> tuple[str | None, str | None, str | None]:
    key = (
        os.getenv("AZURE_SPEECH_KEY")
        or os.getenv("SPEECH_KEY")
        or config.get("speechKey")
    )
    region = (
        os.getenv("AZURE_SPEECH_REGION")
        or os.getenv("SPEECH_REGION")
        or config.get("speechRegion")
    )
    endpoint = os.getenv("AZURE_SPEECH_ENDPOINT") or config.get("speechEndpoint")
    return key, region, endpoint


def build_speech_config(speech_key: str | None, speech_region: str | None, speech_endpoint: str | None):
    import azure.cognitiveservices.speech as speechsdk

    if speech_key and speech_region:
        return speechsdk.SpeechConfig(subscription=speech_key, region=speech_region)

    # Key auth unavailable (disableLocalAuth=true) — fall back to AAD token
    if not speech_endpoint or not speech_region:
        raise ValueError(
            "Speech config missing. Set AZURE_SPEECH_REGION and AZURE_SPEECH_ENDPOINT "
            "(or AZURE_SPEECH_KEY + AZURE_SPEECH_REGION for key auth)."
        )
    from azure.identity import DefaultAzureCredential

    subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID", "")
    resource_group = os.getenv("AZURE_RESOURCE_GROUP", "")
    speech_name = os.getenv("AZURE_SPEECH_NAME", "")
    resource_id = (
        f"/subscriptions/{subscription_id}"
        f"/resourceGroups/{resource_group}"
        f"/providers/Microsoft.CognitiveServices/accounts/{speech_name}"
    )
    token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
    cfg = speechsdk.SpeechConfig(endpoint=speech_endpoint.rstrip("/"))
    cfg.authorization_token = f"aad#{resource_id}#{token}"
    return cfg


def read_input_text(text_arg: str | None, input_file: str | None) -> str:
    if input_file:
        in_path = Path(input_file)
        if not in_path.exists():
            raise ValueError(f"Input file not found: {input_file}")
        if in_path.suffix.lower() == ".docx":
            return extract_docx_text(in_path)
        return in_path.read_text(encoding="utf-8")
    if text_arg:
        return text_arg
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise ValueError("No input text provided. Pass TEXT, --input-file, or pipe stdin.")


def extract_docx_text(docx_path: Path) -> str:
    import docx

    doc = docx.Document(str(docx_path))
    return "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())


def validate_ssml(ssml: str) -> None:
    try:
        ET.fromstring(ssml)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SSML/XML: {exc}") from exc


def to_ssml(text: str, voice: str, rate: str | None, pitch: str | None, volume: str | None) -> str:
    esc = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    rate = rate or "0%"
    pitch = pitch or "+0Hz"
    volume = volume or "+0%"
    return textwrap.dedent(
        f"""
        <speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">
          <voice name="{voice}">
            <prosody rate="{rate}" pitch="{pitch}" volume="{volume}">{esc}</prosody>
          </voice>
        </speak>
        """
    ).strip()


def resolve_output_format(fmt: str):
    import azure.cognitiveservices.speech as speechsdk

    if fmt == "wav":
        return speechsdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm
    if fmt == "mp3":
        return speechsdk.SpeechSynthesisOutputFormat.Audio24Khz48KBitRateMonoMp3
    raise ValueError(f"Unsupported format: {fmt}")


def ensure_personal_voice_consent(args: argparse.Namespace) -> dict | None:
    if not args.enable_personal_voice:
        return None
    if not args.consent_id:
        raise ValueError("--consent-id is required when --enable-personal-voice is used")
    consent_file = Path(args.consent_file)
    if not consent_file.exists():
        raise ValueError(f"Consent metadata file not found: {consent_file}")
    consent = json.loads(consent_file.read_text(encoding="utf-8"))
    if not consent.get("consentRecorded"):
        raise ValueError("consentRecorded must be true in consent metadata")
    if consent.get("consentRecordId") != args.consent_id:
        raise ValueError("--consent-id does not match consentRecordId in consent metadata")
    if not args.no_prompt:
        print("WARNING: Personal/custom voice usage requires explicit consent from the voice owner.")
        confirm = input("Type YES to continue: ").strip()
        if confirm != "YES":
            raise ValueError("Aborted by user")
    return consent


def maybe_rewrite_text_with_foundry(input_text: str, use_foundry_model: bool) -> str:
    if not use_foundry_model:
        return input_text

    endpoint = os.getenv("AZURE_AI_PROJECT_ENDPOINT")
    deployment = os.getenv("AZURE_AI_MODEL_DEPLOYMENT_NAME")
    if not endpoint or not deployment:
        raise ValueError(
            "Foundry rewrite requested but AZURE_AI_PROJECT_ENDPOINT or "
            "AZURE_AI_MODEL_DEPLOYMENT_NAME is missing"
        )

    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential

    client = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())
    openai_client = client.get_openai_client()
    response = openai_client.chat.completions.create(
        model=deployment,
        messages=[
            {
                "role": "system",
                "content": "Rewrite text into a concise, clear talk track while preserving intent.",
            },
            {"role": "user", "content": input_text},
        ],
        temperature=0.2,
        max_tokens=1200,
    )
    return response.choices[0].message.content


def play_audio_file(path: Path) -> None:
    if sys.platform.startswith("win"):
        subprocess.run(["powershell", "-NoProfile", "-Command", f"Start-Process '{path}'"], check=False)
        return
    if sys.platform == "darwin":
        subprocess.run(["afplay", str(path)], check=False)
        return
    subprocess.run(["xdg-open", str(path)], check=False)


def cmd_synthesize(args: argparse.Namespace) -> int:
    config = load_config(default_config_path())
    speech_key, speech_region, speech_endpoint = get_speech_settings(config)
    if not speech_key and not speech_endpoint:
        print(
            "Speech config missing. Set AZURE_SPEECH_ENDPOINT and AZURE_SPEECH_REGION "
            "(or AZURE_SPEECH_KEY + AZURE_SPEECH_REGION).",
            file=sys.stderr,
        )
        return EXIT_AUTH_CONFIG_ERROR

    try:
        ensure_personal_voice_consent(args)
        text_input = read_input_text(args.text, args.input_file).strip()
        if not text_input:
            raise ValueError("Input text is empty")

        if args.preset:
            preset = PRESETS.get(args.preset)
            if not preset:
                raise ValueError(f"Unknown preset: {args.preset}")
            args.rate = args.rate or preset["rate"]
            args.pitch = args.pitch or preset["pitch"]
            args.volume = args.volume or preset["volume"]

        text_input = maybe_rewrite_text_with_foundry(text_input, args.use_foundry_model)
    except ValueError as exc:
        print(f"Usage error: {exc}", file=sys.stderr)
        return EXIT_USAGE_ERROR

    try:
        speech_config = build_speech_config(speech_key, speech_region, speech_endpoint)
    except ValueError as exc:
        print(f"Auth error: {exc}", file=sys.stderr)
        return EXIT_AUTH_CONFIG_ERROR
    import azure.cognitiveservices.speech as speechsdk
    speech_config.speech_synthesis_voice_name = args.voice
    speech_config.set_speech_synthesis_output_format(resolve_output_format(args.format))

    out_path = None
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        audio_config = speechsdk.audio.AudioOutputConfig(filename=str(out_path))
    else:
        audio_config = speechsdk.audio.AudioOutputConfig(use_default_speaker=True)

    synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=audio_config)
    try:
        if args.ssml:
            validate_ssml(text_input)
            result = synthesizer.speak_ssml_async(text_input).get()
        else:
            ssml = to_ssml(text_input, args.voice, args.rate, args.pitch, args.volume)
            result = synthesizer.speak_ssml_async(ssml).get()
    except (RuntimeError, OSError, TimeoutError) as exc:
        print(f"Synthesis/network error: {exc}", file=sys.stderr)
        return EXIT_SYNTHESIS_NETWORK_ERROR

    if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
        details = result.cancellation_details
        print(f"Synthesis failed: {details.reason} {details.error_details}", file=sys.stderr)
        return EXIT_SYNTHESIS_NETWORK_ERROR

    if args.play and out_path:
        play_audio_file(out_path)

    duration_ms = result.audio_duration.total_seconds() * 1000 if result.audio_duration else -1
    print(
        f"voice={args.voice} format={args.format} output={out_path or '<speaker>'} "
        f"duration_ms={int(duration_ms)}"
    )
    return EXIT_SUCCESS


def cmd_voices(args: argparse.Namespace) -> int:
    config = load_config(default_config_path())
    speech_key, speech_region, speech_endpoint = get_speech_settings(config)
    if not speech_key and not speech_endpoint:
        print(
            "Speech config missing. Set AZURE_SPEECH_ENDPOINT and AZURE_SPEECH_REGION "
            "(or AZURE_SPEECH_KEY + AZURE_SPEECH_REGION).",
            file=sys.stderr,
        )
        return EXIT_AUTH_CONFIG_ERROR

    try:
        speech_config = build_speech_config(speech_key, speech_region, speech_endpoint)
    except ValueError as exc:
        print(f"Auth error: {exc}", file=sys.stderr)
        return EXIT_AUTH_CONFIG_ERROR
    import azure.cognitiveservices.speech as speechsdk
    synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=None)
    result = synthesizer.get_voices_async(args.locale).get()
    for voice in result.voices:
        print(f"{voice.short_name}\t{voice.locale}\t{voice.gender}\t{voice.voice_type}")
    return EXIT_SUCCESS


def cmd_presets(args: argparse.Namespace) -> int:
    if args.presets_cmd == "list":
        for name in sorted(PRESETS):
            print(name)
        return EXIT_SUCCESS
    if args.presets_cmd == "show":
        if args.preset_name not in PRESETS:
            print(f"Unknown preset: {args.preset_name}", file=sys.stderr)
            return EXIT_USAGE_ERROR
        print(json.dumps(PRESETS[args.preset_name], indent=2))
        return EXIT_SUCCESS
    if args.presets_cmd == "apply":
        if args.preset_name not in PRESETS:
            print(f"Unknown preset: {args.preset_name}", file=sys.stderr)
            return EXIT_USAGE_ERROR
        preset = PRESETS[args.preset_name]
        text_input = read_input_text(args.text, args.input_file).strip()
        print(to_ssml(text_input, args.voice, preset["rate"], preset["pitch"], preset["volume"]))
        return EXIT_SUCCESS
    return EXIT_USAGE_ERROR


def cmd_config(args: argparse.Namespace) -> int:
    path = default_config_path()
    cfg = load_config(path)
    if args.config_cmd == "init":
        cfg.setdefault("defaultVoice", "en-US-JennyNeural")
        cfg.setdefault("defaultFormat", "wav")
        cfg.setdefault("speechRegion", os.getenv("AZURE_SPEECH_REGION", ""))
        save_config(path, cfg)
        print(path)
        return EXIT_SUCCESS
    if args.config_cmd == "set":
        cfg[args.key] = args.value
        save_config(path, cfg)
        return EXIT_SUCCESS
    if args.config_cmd == "get":
        val = cfg.get(args.key)
        print("" if val is None else val)
        return EXIT_SUCCESS
    return EXIT_USAGE_ERROR


def parse_speaker_lines(text: str, speaker_name: str) -> list[str]:
    pattern = re.compile(
        rf"^\s*(?:\[?\d{{1,2}}:\d{{2}}(?::\d{{2}})?\]?\s+)?{re.escape(speaker_name)}\s*[:\-]\s*(.+)$",
        re.IGNORECASE,
    )
    lines = []
    for raw in text.splitlines():
        match = pattern.match(raw)
        if match:
            utterance = match.group(1).strip()
            if len(utterance) >= 4:
                lines.append(utterance)
    return lines


def parse_utterance_transcript_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        parts = raw.split("\t", 1)
        if len(parts) != 2:
            continue
        utterance_id, utterance = parts[0].strip(), parts[1].strip()
        if not utterance_id or len(utterance) < 4:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]+", utterance_id):
            continue
        lines.append(utterance)
    return lines


def parse_transcript_lines(text: str, speaker_name: str, path: Path) -> list[str]:
    speaker_lines = parse_speaker_lines(text, speaker_name)
    if speaker_lines:
        return speaker_lines
    if path.name.lower() == "transcript.txt":
        return parse_utterance_transcript_lines(text)
    return []


def load_transcript(path: Path) -> str:
    if path.suffix.lower() == ".docx":
        return extract_docx_text(path)
    return path.read_text(encoding="utf-8", errors="ignore")


def cmd_dataset_build(args: argparse.Namespace) -> int:
    try:
        ensure_personal_voice_consent(args)
    except ValueError as exc:
        print(f"Usage error: {exc}", file=sys.stderr)
        return EXIT_USAGE_ERROR

    transcript_paths: list[Path] = []
    if args.transcript_dir:
        tdir = Path(args.transcript_dir)
        transcript_paths.extend([p for p in tdir.rglob("*") if p.suffix.lower() in {".txt", ".md", ".docx"}])
    transcript_paths.extend(Path(p) for p in (args.transcript_files or []))
    transcript_paths = [p for p in transcript_paths if p.exists()]

    if not transcript_paths:
        print("No transcript files found", file=sys.stderr)
        return EXIT_USAGE_ERROR

    utterances: list[dict] = []
    for file_path in transcript_paths:
        text = load_transcript(file_path)
        for line in parse_transcript_lines(text, args.speaker_name, file_path):
            utterances.append({"source": str(file_path), "text": line})

    if not utterances:
        print("No matching speaker lines found. Check speaker name/transcript formatting.", file=sys.stderr)
        return EXIT_USAGE_ERROR

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    text_file = out_dir / "speaker_utterances.txt"
    jsonl_file = out_dir / "training_text_samples.jsonl"
    manifest_file = out_dir / "dataset_manifest.json"

    text_file.write_text("\n".join(u["text"] for u in utterances) + "\n", encoding="utf-8")
    with jsonl_file.open("w", encoding="utf-8") as f:
        for item in utterances:
            f.write(json.dumps({"text": item["text"]}, ensure_ascii=False) + "\n")

    recordings = []
    if args.recordings_dir:
        rdir = Path(args.recordings_dir)
        recordings = [str(p) for p in rdir.rglob("*") if p.suffix.lower() in {".wav", ".mp3", ".m4a"}]

    manifest = {
        "speakerName": args.speaker_name,
        "generatedAt": datetime.now(tz=timezone.utc).isoformat(),
        "utteranceCount": len(utterances),
        "consentId": args.consent_id,
        "transcriptFiles": [str(p) for p in transcript_paths],
        "recordingCandidates": recordings,
        "notes": "Review output and only use recordings covered by explicit consent.",
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"wrote={text_file}")
    print(f"wrote={jsonl_file}")
    print(f"wrote={manifest_file}")
    return EXIT_SUCCESS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voiceassist", description="Text/SSML to speech CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    synth = sub.add_parser("synthesize")
    synth.add_argument("text", nargs="?")
    synth.add_argument("--voice", default="en-US-JennyNeural")
    synth.add_argument("--ssml", action="store_true")
    synth.add_argument("--input-file")
    synth.add_argument("--output")
    synth.add_argument("--format", default="wav", choices=["wav", "mp3"])
    synth.add_argument("--play", action="store_true")
    synth.add_argument("--rate")
    synth.add_argument("--pitch")
    synth.add_argument("--volume")
    synth.add_argument("--locale", default="en-US")
    synth.add_argument("--timeout", default=60, type=int)
    synth.add_argument("--preset", choices=sorted(PRESETS.keys()))
    synth.add_argument("--enable-personal-voice", action="store_true")
    synth.add_argument("--consent-id")
    synth.add_argument("--consent-file", default="consent.json")
    synth.add_argument("--no-prompt", action="store_true")
    synth.add_argument("--use-foundry-model", action="store_true")
    synth.set_defaults(handler=cmd_synthesize)

    voices = sub.add_parser("voices")
    voices.add_argument("--locale", default="")
    voices.set_defaults(handler=cmd_voices)

    presets = sub.add_parser("presets")
    presets_sub = presets.add_subparsers(dest="presets_cmd", required=True)
    p_list = presets_sub.add_parser("list")
    p_list.set_defaults(handler=cmd_presets)
    p_show = presets_sub.add_parser("show")
    p_show.add_argument("preset_name")
    p_show.set_defaults(handler=cmd_presets)
    p_apply = presets_sub.add_parser("apply")
    p_apply.add_argument("preset_name")
    p_apply.add_argument("text", nargs="?")
    p_apply.add_argument("--voice", default="en-US-JennyNeural")
    p_apply.add_argument("--input-file")
    p_apply.set_defaults(handler=cmd_presets)

    cfg = sub.add_parser("config")
    cfg_sub = cfg.add_subparsers(dest="config_cmd", required=True)
    cfg_init = cfg_sub.add_parser("init")
    cfg_init.set_defaults(handler=cmd_config)
    cfg_set = cfg_sub.add_parser("set")
    cfg_set.add_argument("key")
    cfg_set.add_argument("value")
    cfg_set.set_defaults(handler=cmd_config)
    cfg_get = cfg_sub.add_parser("get")
    cfg_get.add_argument("key")
    cfg_get.set_defaults(handler=cmd_config)

    dataset = sub.add_parser("dataset")
    ds_sub = dataset.add_subparsers(dest="dataset_cmd", required=True)
    ds_build = ds_sub.add_parser("build")
    ds_build.add_argument("--speaker-name", required=True)
    ds_build.add_argument("--transcript-dir")
    ds_build.add_argument("--transcript-files", nargs="*")
    ds_build.add_argument("--recordings-dir")
    ds_build.add_argument("--output-dir", default="output/dataset")
    ds_build.add_argument("--enable-personal-voice", action="store_true", required=True)
    ds_build.add_argument("--consent-id", required=True)
    ds_build.add_argument("--consent-file", default="consent.json")
    ds_build.add_argument("--no-prompt", action="store_true")
    ds_build.set_defaults(handler=cmd_dataset_build)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
