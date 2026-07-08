# Personal Voice Setup — {FULL_NAME}

> **How to use this template:** Replace every `{PLACEHOLDER}` with the actual value for your speaker before proceeding.
>
> | Placeholder | Example |
> |---|---|
> | `{FULL_NAME}` | Jane Doe |
> | `{FIRST_LAST}` | jane-doe |
> | `{COMPANY}` | Contoso |
> | `{CONSENT_ID}` | consent-jane-doe |
> | `{PROJECT_ID}` | project-jane-doe |
> | `{VOICE_ID}` | voice-jane-doe |
> | `{SPEECH_ENDPOINT}` | https://cog-speech-zye4iwm6puphi.cognitiveservices.azure.com |

This document describes the end-to-end process to create a personal voice for {FULL_NAME},
who has given explicit consent to use their voice for synthesis.

---

## Prerequisites

- Azure AI Speech resource provisioned (`azd up` if not already done)
- `.env` configured with `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`
- Recordings of `{FULL_NAME}`'s voice (`.wav`, `.mp3`, or `.m4a`)
- Transcripts of `{FULL_NAME}` speaking (`.txt` or `.docx`)
- `{FULL_NAME}`'s verbal consent statement recorded as an audio file

---

## Step 1 — Record Consent

`{FULL_NAME}` must read the Azure Personal Voice consent statement aloud. This recording is required by Azure Speech Studio when submitting the voice model.

### Exact consent statement (en-US)

`{FULL_NAME}` must say the following verbatim:

> "I {FULL_NAME} am aware that recordings of my voice will be used by {COMPANY} to create and use a synthetic version of my voice."

The general template from [Microsoft's documentation](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/personal-voice-create-consent) is:

> "I [state your first and last name] am aware that recordings of my voice will be used by [state the name of the company] to create and use a synthetic version of my voice."

### Recording requirements

- Format: WAV or MP3
- Sample rate: 16 kHz, 24 kHz, 44.1 kHz, or 48 kHz
- Bit depth (WAV): 16-bit, 24-bit, or 32-bit
- MP3 bitrate: 128, 192, 256, or 320 kbps
- Single speaker, clear audio, minimal background noise

Save the recording as `recordings/{FIRST_LAST}/consent-statement.wav`.  
Keep this recording — it must be uploaded to Speech Studio alongside training data.

---

## Step 2 — Create the Consent Metadata File

Create `{FIRST_LAST}-consent.json` in the project root:

```json
{
  "voiceOwner": "{FULL_NAME}",
  "company": "{COMPANY}",
  "consentRecorded": true,
  "consentStatementVersion": "en-US",
  "consentRecordId": "{CONSENT_ID}",
  "dateCaptured": "<ISO 8601 date>",
  "notes": "<optional notes>"
}
```

---

## Step 3 — Organize Source Material

```
recordings/
  {FIRST_LAST}/
    consent-statement.wav   ← required consent recording
    sample-01.wav
    sample-02.wav
    ...

transcripts/
  {FIRST_LAST}/
    meeting-notes.docx
    talk-track.txt
    ...
```

Recordings should be:
- Clear, single-speaker audio
- Minimal background noise
- 16kHz or higher sample rate, mono or stereo WAV preferred

---

## Step 3b — Extract Speaker Audio from a Meeting Recording

If the source is a multi-speaker recording (e.g. a Teams meeting), use `extract_speaker.py` to isolate `{FULL_NAME}`'s audio before transcription.

Download the MP4 and save it to `recordings/{FIRST_LAST}/<meeting-filename>.mp4`, then choose one of the two approaches below.

### Option A — Automatic speaker diarization (recommended)

Requires a free HuggingFace token and accepting the model terms at [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1).

```bash
pip install pyannote-audio

python extract_speaker.py recordings/{FIRST_LAST}/<meeting-filename>.mp4 \
  --speaker 0 \
  --output recordings/{FIRST_LAST}/{FIRST_LAST}-extracted.wav \
  --hf-token <your_hf_token>
```

`--speaker 0` selects the speaker with the most total speaking time. The script prints a ranked summary of all detected speakers — verify `{FULL_NAME}` is speaker `[0]` before proceeding. Use a higher index if not.

### Option B — Manual trim (quick, no token needed)

If you know the speaker's time window from the recording timeline, trim that range directly:

```bash
python extract_speaker.py recordings/{FIRST_LAST}/<meeting-filename>.mp4 \
  --manual-start 0 \
  --manual-end 600 \
  --output recordings/{FIRST_LAST}/{FIRST_LAST}-first-10min.wav
```

Adjust `--manual-start` and `--manual-end` (in seconds) to match the speaker's talking window in the recording.

Both options output a **16kHz mono WAV** — the required format for Azure Personal Voice training.

---

## Step 3c — Transcribe the Extracted Audio

```bash
python transcribe.py recordings/{FIRST_LAST}/{FIRST_LAST}-extracted.wav \
  --model medium \
  --language en \
  --format txt \
  --output transcripts/{FIRST_LAST}/meeting.txt \
  --verbose
```

Then open `transcripts/{FIRST_LAST}/meeting.txt` and prefix each line with `{FULL_NAME}: ` so the dataset builder can match the speaker name:

```
{FULL_NAME}: So the ask here is that we move the deployment window to next sprint.
{FULL_NAME}: I can take that action item and follow up with the team directly.
```

The dataset builder also accepts `transcript.txt` files that use utterance IDs with tab-separated text, for example:

```text
{FIRST_LAST}_001	So the ask here is that we move the deployment window to next sprint.
{FIRST_LAST}_002	I can take that action item and follow up with the team directly.
```

---

## Step 4 — Build the Training Dataset

Activate the virtual environment, then run:

```bash
.\.venv\Scripts\Activate.ps1

python cli.py dataset build \
  --speaker-name "{FULL_NAME}" \
  --transcript-dir transcripts/{FIRST_LAST} \
  --recordings-dir recordings/{FIRST_LAST} \
  --output-dir output/dataset/{FIRST_LAST} \
  --enable-personal-voice \
  --consent-id {CONSENT_ID} \
  --consent-file {FIRST_LAST}-consent.json
```

### Output artifacts

| File | Description |
|------|-------------|
| `output/dataset/{FIRST_LAST}/speaker_utterances.txt` | Lines attributed to `{FULL_NAME}` extracted from transcripts |
| `output/dataset/{FIRST_LAST}/training_text_samples.jsonl` | Training text candidates in JSONL format |
| `output/dataset/{FIRST_LAST}/dataset_manifest.json` | Manifest with consent ID, file list, and review reminder |

**Review all output files before uploading.** Only include recordings covered by `{FULL_NAME}`'s explicit consent.

---

## Step 5 — Submit to Azure Speech Studio

Or submit via API (token auth):

```powershell
$token = (az account get-access-token --resource "https://cognitiveservices.azure.com" --query accessToken -o tsv)

# 1. Create project
curl.exe -s -X PUT -H "Authorization: Bearer $token" -H "Content-Type: application/json" `
  -d '{"description":"{FULL_NAME} personal voice","kind":"PersonalVoice"}' `
  "{SPEECH_ENDPOINT}/customvoice/projects/{PROJECT_ID}?api-version=2024-02-01-preview"

# 2. Upload consent
curl.exe -s -X POST -H "Authorization: Bearer $token" `
  -F "projectId={PROJECT_ID}" -F "voiceTalentName={FULL_NAME}" `
  -F "companyName={COMPANY}" -F "locale=en-US" `
  -F "audiodata=@recordings/{FIRST_LAST}/consent-statement.wav" `
  "{SPEECH_ENDPOINT}/customvoice/consents/{CONSENT_ID}?api-version=2024-02-01-preview"

# 3. Create voice (requires Personal Voice access approved at https://aka.ms/customneural)
curl.exe -s -X POST -H "Authorization: Bearer $token" `
  -F "projectId={PROJECT_ID}" -F "consentId={CONSENT_ID}" `
  -F "audiodata=@recordings/{FIRST_LAST}/{FIRST_LAST}-training.wav" `
  "{SPEECH_ENDPOINT}/customvoice/personalvoices/{VOICE_ID}?api-version=2024-02-01-preview"
```

Or via Speech Studio UI:

1. Go to [Azure Speech Studio](https://speech.microsoft.com) → **Custom voice** → **Personal voice**
2. Create a new project and select your Speech resource
3. Upload `recordings/{FIRST_LAST}/consent-statement.wav` as the consent recording
4. Upload the training recordings from `recordings/{FIRST_LAST}/`
5. Upload `output/dataset/{FIRST_LAST}/training_text_samples.jsonl` as the training script
6. Reference `consentRecordId: {CONSENT_ID}` in the submission metadata
7. Submit for training — training typically completes within a few hours

---

## Step 6 — Synthesize Using the Personal Voice

Once the personal voice model is deployed, retrieve the `speakerProfileId` from the API response or Speech Studio, then synthesize using SSML:

```bash
python cli.py synthesize "Hello, this is a test of the personal voice." \
  --voice DragonLatestNeural \
  --output output/{FIRST_LAST}-greeting.wav \
  --play
```

For full personal voice fidelity, use SSML with the `speakerProfileId` directly:

```xml
<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis'
       xmlns:mstts='http://www.w3.org/2001/mstts' xml:lang='en-US'>
  <voice name='DragonLatestNeural'>
    <mstts:ttsembedding speakerProfileId='<speakerProfileId from API>'>
      Hello, I am joining the meeting now.
    </mstts:ttsembedding>
  </voice>
</speak>
```

Save as `{FIRST_LAST}-greeting.ssml` and run:

```bash
python cli.py synthesize --input-file {FIRST_LAST}-greeting.ssml --ssml \
  --output output/{FIRST_LAST}-greeting.wav --play
```

---

## Safety Reminders

- `{FULL_NAME}`'s consent is tied to `consentRecordId: {CONSENT_ID}` — keep `{FIRST_LAST}-consent.json` and the consent audio on file
- Do not use the voice for any purpose outside the agreed scope
- If `{FULL_NAME}` revokes consent, delete the voice model from Speech Studio and run: `curl.exe -X DELETE -H "Authorization: Bearer $token" "{SPEECH_ENDPOINT}/customvoice/personalvoices/{VOICE_ID}?api-version=2024-02-01-preview"`
- Training data and recordings should be stored securely and not shared
