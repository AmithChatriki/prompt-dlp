# Build the app and its installer on this machine, the same way the release
# workflow does. Needs Python 3.11+ and Inno Setup 6:
#   winget install JRSoftware.InnoSetup      (or https://jrsoftware.org/isdl.php)
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

# Find Inno Setup first, so a missing compiler fails in a second, not after the build.
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { $iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source }
if (-not $iscc) {
    throw "Inno Setup 6 is not installed. Install it with: winget install JRSoftware.InnoSetup (then open a new terminal)."
}

# A clean environment, so only Prompt DLP's own dependencies are bundled, not
# whatever else is installed in the global Python.
$venv = "build\venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { python -m venv $venv }
$python = "$venv\Scripts\python.exe"
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -e ".[windows]" pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Installing build dependencies failed." }

& $python packaging/make_icon.py
& $python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging/prompt-dlp.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$test = Start-Process dist\prompt-dlp\prompt-dlp.exe -ArgumentList "selftest" -Wait -PassThru
Get-Content "$env:LOCALAPPDATA\PromptDLP\selftest.log"
if ($test.ExitCode -ne 0) { throw "The built app failed its self-test (see above)." }

$version = & $python -c "import prompt_dlp; print(prompt_dlp.__version__)"
& $iscc "/DAppVersion=$version" packaging\installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }
Write-Host "`nInstaller for version ${version}: dist\installer\PromptDLP-Setup.exe"
