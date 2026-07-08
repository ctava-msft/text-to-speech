# VoiceAssist CLI

VoiceAssist is a consent-aware CLI for text-to-speech workflows.

Core capabilities:
- Convert text, stdin, plain files, and Word files (.docx) into spoken audio.
- Support SSML for prosody control.
- Generate audio to speaker and/or file (wav/mp3).
- Prepare speaker-specific training text candidates from transcripts, with explicit consent gating.
- Optionally rewrite talk tracks through a Foundry-hosted model before synthesis.

## Safety Boundaries

This project enforces a consent-first workflow for any personal/custom voice data preparation:
- Personal voice mode is disabled by default.
- Dataset extraction requires --enable-personal-voice, --consent-id, and a consent.json file.
- The tool prompts every run unless --no-prompt is explicitly set.
- Output artifacts include warnings and metadata only; you must review data before training.

## Quick Start

1) Provision Azure resources

```bash
azd up
```

Resources provisioned:
- Azure AI Speech (SpeechServices) for synthesis.
- Azure AI Foundry account + default project.
- Model deployment (for optional text rewrite step).

2) Install dependencies

```bash
pip install -r requirements.txt
```

3) Configure environment

Copy sample.env to .env and fill values.

4) Run synthesis

```bash
python cli.py synthesize "Hello team, starting the meeting now." --play
python cli.py synthesize --input-file talk-track.docx --output output/talk.wav
python cli.py synthesize --input-file speech.ssml --ssml --output output/talk.mp3 --format mp3
```

## CLI Commands

### Synthesize

```bash
python cli.py synthesize [TEXT] [options]
```

Options include:
- --voice, --locale
- --input-file, --ssml
- --output, --format wav|mp3, --play
- --rate, --pitch, --volume
- --preset meeting|whisper|announcement
- --use-foundry-model
- --enable-personal-voice --consent-id <id> --consent-file consent.json

### Voices

```bash
python cli.py voices --locale en-US
```

### Presets

```bash
python cli.py presets list
python cli.py presets show meeting
python cli.py presets apply meeting "Status update in 30 seconds"
```

### Config

```bash
python cli.py config init
python cli.py config set defaultVoice en-US-JennyNeural
python cli.py config get defaultVoice
```

### Dataset Preparation (Consent-Gated)

```bash
python cli.py dataset build \
  --speaker-name "Alex Kim" \
  --transcript-dir transcripts \
  --recordings-dir recordings \
  --output-dir output/dataset/alex \
  --enable-personal-voice \
  --consent-id consent-123 \
  --consent-file consent.json
```

Outputs:
- speaker_utterances.txt
- training_text_samples.jsonl
- dataset_manifest.json

Accepted transcript formats:
- `Speaker Name: utterance text`
- `transcript.txt` lines in utterance form: `utterance_id<TAB>utterance text`

## Word Document Talk Track

You can extract .docx content directly:

```bash
python parse_docx.py talk-track.docx --output output/talk-track.txt
```

Or synthesize directly from .docx:

```bash
python cli.py synthesize --input-file talk-track.docx --play
```

## Windows Package

If you need to hand this to a Windows coworker who will not use VS Code, see [windows-distribution.md](windows-distribution.md).

## Consent Metadata Schema

consent.json example:

```json
{
  "voiceOwner": "Full Name",
  "company": "Microsoft",
  "consentRecorded": true,
  "consentStatementVersion": "en-US",
  "consentRecordId": "consent-123",
  "dateCaptured": "2026-04-03T00:00:00Z",
  "notes": "optional"
}
```
