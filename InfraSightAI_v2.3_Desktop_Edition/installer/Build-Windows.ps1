$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
Set-Location $Root
python -m venv .build-venv
& .\.build-venv\Scripts\python.exe -m pip install --upgrade pip
& .\.build-venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
# Engine and launcher are separate executables; use onedir for reliable Qt plugin loading.
& .\.build-venv\Scripts\pyinstaller.exe --noconfirm --clean --onedir --name InfraSightEngine --collect-all google.genai --hidden-import app.main --hidden-import app.monitor --hidden-import app.network_discovery --hidden-import ai_engine.troubleshooting --add-data "app\dashboard.html;app" service\engine_host.py
& .\.build-venv\Scripts\pyinstaller.exe --noconfirm --clean --onedir --windowed --name InfraSightLauncher --collect-all PySide6 desktop\launcher.py
Write-Host 'Build output: dist\InfraSightEngine and dist\InfraSightLauncher' -ForegroundColor Green
Write-Host 'Next: package both folders and ProgramData setup with the Inno Setup script.'
