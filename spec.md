# Speckit: VoiceAssist CLI (Constitution + Specification)

> Single-file Speckit artifact: constitution + spec for a CLI utility that turns typed text into generated speech.
> Intended to be split later into `.specify/memory/constitution.md` and `spec.md` if desired. [5](https://eng.ms/cid/41853d28-b6f3-433c-875b-0a27a816c5f2/fid/23f49055351d116fc00324cf339519f0bd58d30abe8751d5a00c4ae983c11387)[6](https://learn.microsoft.com/en-us/training/modules/spec-driven-development-github-spec-kit-greenfield-intro/)

---

## 0) Problem Statement (Why)
A coworker is losing their voice and needs a low-friction way to **type** what they want to say and have the system **speak it out loud / generate an audio file**. The tool should prioritize immediate usability (standard neural voices) and optionally support “my voice” experiences **only when explicit consent and required gating are satisfied**. [7](https://docs.azure.cn/en-us/ai-services/speech-service/text-to-speech)[1](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/personal-voice-create-consent)[2](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/custom-neural-voice)[4](https://teams.microsoft.com/l/message/19:meeting_ODIwOGE4ZjctMTVhOS00M2Q0LWI4N2YtMWY2MWRlZGE0Yjlm@thread.v2/1775227431008?context=%7B%22contextType%22:%22chat%22%7D)

---

# 1) CONSTITUTION (Governing Principles)

## 1.1 Safety & Responsible Use (Non‑Negotiables)
1. **No deception or impersonation**: The tool must not be positioned or used to impersonate another person.
2. **Personal/custom voice is consent-gated**: Any feature that uses a synthetic voice modeled after a real person must require and retain evidence of **explicit consent** from the voice owner. Microsoft’s personal/custom voice flows require a recorded consent statement for creation/use. [1](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/personal-voice-create-consent)[2](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/custom-neural-voice)[3](https://ai.azure.com/explore/aiservices/speech/customneuralvoice)
3. **Default to standard voices**: The “happy path” uses standard neural voices (high-quality out of the box) to help immediately, without requiring custom voice setup. [7](https://docs.azure.cn/en-us/ai-services/speech-service/text-to-speech)[8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)
4. **Data minimization**: Store the minimum needed. Typed text, credentials, and generated audio are sensitive; avoid logging raw text by default (allow an opt-in debug mode with redaction).

## 1.2 Quality Bars
1. **Deterministic CLI behavior**: Clear exit codes, predictable outputs, and repeatable synthesis given the same inputs.
2. **Accessibility first**: The CLI must be easy to run during meetings; include “speak now” mode and file output mode.
3. **SSML support**: The tool must support Speech Synthesis Markup Language (SSML) to control voice, style, rate, pitch, volume, etc. [9](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-voice)[8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)
4. **No-code parity mindset**: The audio content creation tool exists for no-code tuning, and developers can then integrate SSML via SDK/CLI; our CLI should accept SSML so tuned scripts can be reused. [8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)

## 1.3 Security & Compliance
1. **Secrets management**: Credentials must be read from environment variables or secure OS mechanisms; never written to disk by default.
2. **Least privilege**: Use only the minimum permissions required for speech synthesis.
3. **Auditability**: Provide an optional audit log mode that records metadata only (timestamp, voice name, output format, duration), not raw text.

## 1.4 Engineering Standards
1. **Cross-platform**: Windows, macOS, Linux.
2. **Simple install**: Single-binary or one-command install.
3. **Testable**: Unit tests for argument parsing, SSML validation, and I/O; integration tests behind a flag (requires credentials).
4. **Observability**: Structured logs; debug traces off by default.

## 1.5 UX Rules
1. **Fast path**: `voiceassist "text here"` should “just work” (defaults).
2. **Ergonomics**: Accept stdin piping, text files, and SSML files.
3. **Safe defaults**: Default voice = a standard neural voice; custom/personal voice requires explicit opt-in flags + confirmation prompts.

---

# 2) SPECIFICATION (What to Build)

## 2.1 Product Goals
P0 goals:
- Convert user-provided text to spoken audio using **standard neural TTS voices**. [7](https://docs.azure.cn/en-us/ai-services/speech-service/text-to-speech)[8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)
- Allow SSML input for prosody and voice controls (rate/pitch/volume, styles where available). [9](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-voice)[8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)
- Output to:
  - speakers (playback), and/or
  - audio file (e.g., `.wav`, `.mp3`)
- Run cross-platform with a consistent CLI experience.

P1 goals:
- Voice selection helpers (list voices, show examples).
- Presets for “meeting voice” (slower, clearer), “whisper”, “announcement” via SSML templates (templates are tool content, not vendor claims).

P2 goals:
- Optional “personal/custom voice” mode that uses a configured custom voice endpoint **only after** consent gating is satisfied by the operator (see §2.7). [1](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/personal-voice-create-consent)[2](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/custom-neural-voice)[3](https://ai.azure.com/explore/aiservices/speech/customneuralvoice)

## 2.2 Non‑Goals
- Not a full conversational agent.
- Not a voice changer / real-time microphone voice conversion.
- Not a tool to clone or imitate anyone’s voice without explicit consent and proper gating.

## 2.3 Users & Scenarios
Primary user: Employee who temporarily or permanently cannot speak comfortably.

Core scenarios:
1. **Quick say**: type a sentence and play it immediately.
2. **Prepared remarks**: generate audio files for a meeting/presentation.
3. **Tuned speech**: use SSML to slow down, add pauses, emphasize names.
4. **(Optional) voice preservation**: speak using a personal/custom voice endpoint *only if consent prerequisites are met*. [1](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/personal-voice-create-consent)[2](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/custom-neural-voice)[3](https://ai.azure.com/explore/aiservices/speech/customneuralvoice)

## 2.4 Functional Requirements

### 2.4.1 CLI Commands
The CLI executable name: `voiceassist`

**Command: synthesize**
- `voiceassist synthesize [TEXT]`
- If `TEXT` omitted, read from stdin.
- Flags:
  - `--voice <name>`: choose a standard voice name (string)
  - `--ssml`: treat input as SSML instead of plain text
  - `--input-file <path>`: read input from a file
  - `--output <path>`: write audio file to disk
  - `--format <wav|mp3>`: output format (default `wav`)
  - `--play`: play audio after generation (default true if no `--output`)
  - `--rate <x>` / `--pitch <x>` / `--volume <x>`: convenience flags that compile to SSML (implementation detail allowed)
  - `--locale <xx-XX>`: locale hint for voice selection
  - `--timeout <seconds>`

**Command: voices**
- `voiceassist voices`
- Lists available standard voices (retrieved from configured service/catalog).

**Command: presets**
- `voiceassist presets list`
- `voiceassist presets show <preset>`
- `voiceassist presets apply <preset> [TEXT]`
- Presets produce SSML scaffolding (pause/pace/emphasis) consistent with SSML capability. [9](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-voice)

**Command: config**
- `voiceassist config init`
- Creates a local config file *without secrets* (stores region, defaults, last-used voice).
- `voiceassist config set ...` / `get ...`

### 2.4.2 Text-to-Speech Backend
- Must support Azure Speech text-to-speech with standard neural voices. [7](https://docs.azure.cn/en-us/ai-services/speech-service/text-to-speech)[8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)
- Must support SSML-based control of voice and sound. [9](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-voice)
- Must provide a path for “no-code tuned SSML” to be pasted in and synthesized (parity with Audio Content Creation tooling). [8](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/how-to-audio-content-creation)

### 2.4.3 Input Handling
- Accept:
  - Inline string
  - stdin
  - file input (text or SSML)
- Must validate:
  - Empty input -> error with helpful usage
  - If `--ssml`, basic XML well-formedness check (best-effort).

### 2.4.4 Output Handling
- If `--output` present, write file; ensure directory exists or create it.
- If `--play`, play audio via platform-appropriate mechanism.
- Always print a short summary:
  - voice used
  - format
  - output path (if any)
  - duration (if measurable)

## 2.5 Reliability Requirements
- Clear exit codes:
  - `0` success
  - `2` CLI usage error
  - `3` auth/config error
  - `4` synthesis/network error
- Retries:
  - Allowed only for transient failures; must not duplicate playback unexpectedly.
- Offline behavior:
  - If not configured, fail fast with a configuration hint.

## 2.6 Security & Privacy Requirements
- Secrets never written to config by default.
- No raw-text logging by default.
- Optional `--telemetry` flag:
  - off by default
  - if enabled, collect only anonymous usage counts and error codes (no raw text).

## 2.7 “Personal/Custom Voice” Requirements (Consent-Gated)
This section is **disabled by default** and must be explicitly enabled by:
- `--enable-personal-voice` AND
- An affirmative interactive prompt **every run** unless `--no-prompt` is set.

Consent gating rules:
1. The tool must require the operator to supply:
   - `--consent-id <id>` referencing a consent record, and
   - a local `consent.json` metadata file (format defined by this spec).
2. The tool must display a warning:
   - “Personal/custom voice creation and usage requires explicit consent from the voice owner.”
3. The tool must refuse to run personal/custom voice mode if the consent metadata is missing.

Rationale:
- Microsoft’s personal voice feature requires explicit consent and a recorded consent statement. [1](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/personal-voice-create-consent)
- Custom voice workflows require voice talent consent and access is limited by eligibility/criteria. [2](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/custom-neural-voice)[3](https://ai.azure.com/explore/aiservices/speech/customneuralvoice)

Consent metadata schema (tool-defined; do not store audio):
```json
{
  "voiceOwner": "Full Name",
  "company": "Microsoft",
  "consentRecorded": true,
  "consentStatementVersion": "en-US",
  "consentRecordId": "string",
  "dateCaptured": "ISO-8601",
  "notes": "optional"
}