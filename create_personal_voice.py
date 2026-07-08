#!/usr/bin/env python3
"""
create_personal_voice.py — Submit an Azure Personal Voice training job.

Reads all configuration from .env (or environment variables).
Uses DefaultAzureCredential (managed identity, az CLI, VS Code, etc.) for auth.
Polls until the voice reaches Succeeded or Failed status.

Required .env variables:
    AZURE_SPEECH_ENDPOINT   Custom subdomain endpoint, e.g.
                            https://cog-speech-<uid>.cognitiveservices.azure.com
    PERSONAL_VOICE_PROJECT_ID   e.g. project-jane-doe
    PERSONAL_VOICE_CONSENT_ID   e.g. consent-jane-doe
    PERSONAL_VOICE_VOICE_ID     e.g. voice-jane-doe
    PERSONAL_VOICE_AUDIO        Path to training WAV, e.g.
                                recordings/jane/jane-training.wav

Optional .env variables:
    PERSONAL_VOICE_POLL_INTERVAL   Seconds between status polls (default: 30)
    PERSONAL_VOICE_API_VERSION     API version (default: 2024-02-01-preview)

Usage:
    python create_personal_voice.py
    python create_personal_voice.py --status-only   # poll existing voice
    python create_personal_voice.py --dry-run       # print config and exit
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()

API_VERSION = os.getenv("PERSONAL_VOICE_API_VERSION", "2024-02-01-preview")
POLL_INTERVAL = int(os.getenv("PERSONAL_VOICE_POLL_INTERVAL", "30"))


def get_config() -> dict:
    required = {
        "endpoint": os.getenv("AZURE_SPEECH_ENDPOINT"),
        "project_id": os.getenv("PERSONAL_VOICE_PROJECT_ID"),
        "consent_id": os.getenv("PERSONAL_VOICE_CONSENT_ID"),
        "voice_id": os.getenv("PERSONAL_VOICE_VOICE_ID"),
        "audio_path": os.getenv("PERSONAL_VOICE_AUDIO"),
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        print(
            f"ERROR: Missing required .env variables: {', '.join(missing)}\n"
            "Copy sample.env to .env and fill in the PERSONAL_VOICE_* values.",
            file=sys.stderr,
        )
        sys.exit(1)
    required["endpoint"] = required["endpoint"].rstrip("/")
    return required


def get_token() -> tuple[str, str]:
    """Return (header_name, header_value) using DefaultAzureCredential."""
    credential = DefaultAzureCredential()
    token = credential.get_token("https://cognitiveservices.azure.com/.default")
    return "Authorization", f"Bearer {token.token}"


def api_request(method: str, url: str, headers: dict, files: dict | None = None,
                json_body: dict | None = None) -> tuple[int, dict]:
    import urllib.request
    import urllib.error

    if files:
        # multipart/form-data via requests (required for file upload)
        try:
            import requests
        except ImportError:
            print("ERROR: 'requests' library required. Run: pip install requests", file=sys.stderr)
            sys.exit(1)
        resp = requests.request(method, url, headers=headers, files=files)
        try:
            return resp.status_code, resp.json()
        except Exception:
            return resp.status_code, {"raw": resp.text}

    # JSON GET/DELETE
    req = urllib.request.Request(url, method=method, headers=headers)
    if json_body:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(json_body).encode()
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = {}
        try:
            body = json.loads(e.read())
        except Exception:
            pass
        return e.code, body


def submit_voice(cfg: dict, auth_header: tuple[str, str]) -> dict:
    audio_path = Path(cfg["audio_path"])
    if not audio_path.exists():
        print(f"ERROR: Training audio not found: {audio_path}", file=sys.stderr)
        sys.exit(1)

    url = f"{cfg['endpoint']}/customvoice/personalvoices/{cfg['voice_id']}?api-version={API_VERSION}"
    headers = {auth_header[0]: auth_header[1]}

    with audio_path.open("rb") as f:
        files = {
            "projectId": (None, cfg["project_id"]),
            "consentId": (None, cfg["consent_id"]),
            "audiodata": (audio_path.name, f, "audio/wav"),
        }
        status_code, body = api_request("POST", url, headers, files=files)

    print(f"Submit response: HTTP {status_code}")
    print(json.dumps(body, indent=2))

    if status_code not in (200, 201):
        err_code = body.get("error", {}).get("innererror", {}).get("code", "")
        if err_code == "InvalidPermissions":
            print(
                "\nAccess not yet granted. Apply at: https://aka.ms/customneural\n"
                "Then retry — or let the janeVoiceRetry background job handle it.",
                file=sys.stderr,
            )
        sys.exit(1)

    return body


def poll_status(cfg: dict, auth_header: tuple[str, str]) -> dict:
    url = f"{cfg['endpoint']}/customvoice/personalvoices/{cfg['voice_id']}?api-version={API_VERSION}"
    headers = {auth_header[0]: auth_header[1]}

    while True:
        status_code, body = api_request("GET", url, headers)
        status = body.get("status", "Unknown")
        print(f"[{time.strftime('%H:%M:%S')}] Status: {status}")

        if status == "Succeeded":
            profile_id = body.get("speakerProfileId", "<not found>")
            print(f"\nVoice ready. speakerProfileId: {profile_id}")
            print("\nTo synthesize, use this SSML:")
            print(f"""
<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis'
       xmlns:mstts='http://www.w3.org/2001/mstts' xml:lang='en-US'>
  <voice name='DragonLatestNeural'>
    <mstts:ttsembedding speakerProfileId='{profile_id}'>
      Hello, this is a test of the personal voice.
    </mstts:ttsembedding>
  </voice>
</speak>""")
            return body

        if status == "Failed":
            print(f"\nTraining failed:\n{json.dumps(body, indent=2)}", file=sys.stderr)
            sys.exit(1)

        time.sleep(POLL_INTERVAL)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an Azure Personal Voice training job.")
    parser.add_argument("--status-only", action="store_true",
                        help="Skip submission and only poll the existing voice status.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print resolved config and exit without making API calls.")
    args = parser.parse_args()

    cfg = get_config()

    if args.dry_run:
        print("Resolved configuration:")
        for k, v in cfg.items():
            print(f"  {k}: {v}")
        print(f"  api_version: {API_VERSION}")
        print(f"  poll_interval: {POLL_INTERVAL}s")
        return

    auth_header = get_token()

    if not args.status_only:
        submit_voice(cfg, auth_header)
        # Re-fetch token for polling (original may expire for long training runs)
        auth_header = get_token()

    poll_status(cfg, auth_header)


if __name__ == "__main__":
    main()
