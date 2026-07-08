Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$packageRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$sourceAppDir = Join-Path $packageRoot "app"
$targetRoot = Join-Path $env:LOCALAPPDATA "VoiceAssist"
$desktopShortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "VoiceAssist Speak.lnk"

if (-not (Test-Path $sourceAppDir)) {
    throw "Expected app payload at '$sourceAppDir'."
}

New-Item -ItemType Directory -Force -Path $targetRoot | Out-Null

$preserveFiles = @(".env", "speak.txt")
$preserveDirectories = @("output")

Get-ChildItem -LiteralPath $sourceAppDir -Force | ForEach-Object {
    $sourcePath = $_.FullName
    $destinationPath = Join-Path $targetRoot $_.Name

    if ($_.PSIsContainer) {
        if ($preserveDirectories -contains $_.Name -and (Test-Path $destinationPath)) {
            return
        }

        if (Test-Path $destinationPath) {
            Remove-Item -LiteralPath $destinationPath -Recurse -Force
        }

        Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Recurse -Force
        return
    }

    if (($preserveFiles -contains $_.Name) -and (Test-Path $destinationPath)) {
        return
    }

    Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Force
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($desktopShortcutPath)
$shortcut.TargetPath = Join-Path $targetRoot "run-speak.cmd"
$shortcut.WorkingDirectory = $targetRoot
$shortcut.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,167"
$shortcut.Save()

Write-Host "Installed VoiceAssist to $targetRoot"
Write-Host "Desktop shortcut created at $desktopShortcutPath"
Write-Host "If .env is not present in the install folder, copy .env.example to .env and fill in Azure Speech values."
