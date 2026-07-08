@echo off
setlocal

set "APP_DIR=%~dp0"
pushd "%APP_DIR%"

voiceassist-speak.exe
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
  echo.
  echo VoiceAssist failed with exit code %EXIT_CODE%.
  echo Check that .env is present next to this launcher and contains valid Azure Speech settings.
  pause
)

popd
exit /b %EXIT_CODE%
