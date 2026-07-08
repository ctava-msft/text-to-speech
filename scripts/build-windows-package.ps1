param(
    [switch]$IncludeEnvFile,
    [string]$PythonExe = ".\.venv\Scripts\python.exe"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Invoke-Step {
    param(
        [scriptblock]$Action,
        [string]$Description
    )

    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE."
    }
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$packageRoot = Join-Path $repoRoot "package"
$stageRoot = Join-Path $packageRoot "voiceassist-windows"
$stageAppRoot = Join-Path $stageRoot "app"
$distRoot = Join-Path $repoRoot "dist\voiceassist-speak"
$buildRoot = Join-Path $repoRoot "build"
$zipPath = Join-Path $packageRoot "voiceassist-windows.zip"
$resolvedPython = Join-Path $repoRoot $PythonExe

if (-not (Test-Path $resolvedPython)) {
    throw "Python executable not found at '$resolvedPython'."
}

Push-Location $repoRoot
try {
    Invoke-Step -Description "Build dependency installation" -Action {
        & $resolvedPython -m pip install -r requirements-build.txt
    }

    if (Test-Path $buildRoot) {
        Remove-Item -LiteralPath $buildRoot -Recurse -Force
    }

    if (Test-Path (Join-Path $repoRoot "dist")) {
        Remove-Item -LiteralPath (Join-Path $repoRoot "dist") -Recurse -Force
    }

    if (Test-Path $stageRoot) {
        Remove-Item -LiteralPath $stageRoot -Recurse -Force
    }

    if (Test-Path $zipPath) {
        Remove-Item -LiteralPath $zipPath -Force
    }

    Invoke-Step -Description "PyInstaller build" -Action {
        & $resolvedPython -m PyInstaller packaging\voiceassist-speak.spec --noconfirm --clean
    }

    New-Item -ItemType Directory -Force -Path $stageAppRoot | Out-Null
    Get-ChildItem -LiteralPath $distRoot -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $stageAppRoot -Recurse -Force
    }
    Copy-Item -LiteralPath (Join-Path $repoRoot "packaging\run-speak.cmd") -Destination (Join-Path $stageAppRoot "run-speak.cmd") -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot "packaging\install.ps1") -Destination (Join-Path $stageRoot "install.ps1") -Force

    if (Test-Path (Join-Path $repoRoot "speak.txt")) {
        Copy-Item -LiteralPath (Join-Path $repoRoot "speak.txt") -Destination (Join-Path $stageAppRoot "speak.txt") -Force
    }
    else {
        "say something" | Set-Content -LiteralPath (Join-Path $stageAppRoot "speak.txt") -Encoding utf8
    }

    if ($IncludeEnvFile) {
        $envPath = Join-Path $repoRoot ".env"
        if (-not (Test-Path $envPath)) {
            throw "-IncludeEnvFile was set, but .env was not found in the repo root."
        }
        Copy-Item -LiteralPath $envPath -Destination (Join-Path $stageAppRoot ".env") -Force
    }

    Copy-Item -LiteralPath (Join-Path $repoRoot "sample.env") -Destination (Join-Path $stageAppRoot ".env.example") -Force
    New-Item -ItemType Directory -Force -Path (Join-Path $stageAppRoot "output") | Out-Null
    Copy-Item -LiteralPath (Join-Path $repoRoot "windows-distribution.md") -Destination (Join-Path $stageRoot "README.md") -Force

    Compress-Archive -Path (Join-Path $stageRoot "*") -DestinationPath $zipPath

    Write-Host "Built package at $stageRoot"
    Write-Host "Created zip at $zipPath"
}
finally {
    Pop-Location
}
