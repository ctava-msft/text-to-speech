# Windows Distribution

This repo can produce a Windows-friendly package for coworkers who do not have VS Code or Python installed.

## What the coworker gets

The built package contains:

- `voiceassist-speak.exe` for the fixed `speak.txt` workflow
- `run-speak.cmd` so they can double-click a launcher instead of opening a terminal
- `speak.txt` which they can edit in Notepad
- `.env.example` for Azure Speech configuration
- `install.ps1` to install under `%LOCALAPPDATA%\VoiceAssist`

After install, the coworker flow is:

1. Edit `speak.txt`
2. Double-click `VoiceAssist Speak` on the desktop
3. The app writes `output\speak.wav` and plays it

## Build the package

From the repo root:

```powershell
.\scripts\build-windows-package.ps1
```

If you want the package to include the current `.env` so it is immediately usable on the coworker's laptop, build with:

```powershell
.\scripts\build-windows-package.ps1 -IncludeEnvFile
```

That produces:

- `package\voiceassist-windows\`
- `package\voiceassist-windows.zip`

## Install on the coworker laptop

1. Copy `voiceassist-windows.zip` to the laptop and unzip it.
2. Open PowerShell in the unzipped folder.
3. Run:

```powershell
.\install.ps1
```

The installer copies the app to `%LOCALAPPDATA%\VoiceAssist` and creates a desktop shortcut.

## Configuration

If the package was not built with `-IncludeEnvFile`, the coworker must set up configuration once:

1. In `%LOCALAPPDATA%\VoiceAssist`, copy `.env.example` to `.env`
2. Fill in either:
   - `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`
   - or `AZURE_SPEECH_ENDPOINT` and `AZURE_SPEECH_REGION`

For the simplest Windows-only handoff, key auth is the least operationally fragile because it does not require Azure CLI, VS Code, or interactive developer credentials on the coworker laptop.

## Notes

- Reinstalling preserves the existing `speak.txt`, `.env`, and `output` folder.
- The launcher runs from the install directory, so relative files resolve correctly.
- The app uses the same synthesis code path as `python cli.py synthesize --input-file speak.txt --output output/speak.wav --play`.
