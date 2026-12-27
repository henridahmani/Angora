# Construit Agora.exe (Windows 10/11, 64 bits) et l'archive portable.
# Utilisation : clic droit > "Exécuter avec PowerShell", ou :
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $root

Write-Host "1/4 - Environnement virtuel" -ForegroundColor Cyan
if (-not (Test-Path ".venv")) { python -m venv .venv }
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip | Out-Null
& ".\.venv\Scripts\python.exe" -m pip install "fastapi>=0.110" "uvicorn[standard]>=0.27" "httpx>=0.27" "pydantic>=2.5" pyinstaller

Write-Host "2/4 - Compilation de l'executable" -ForegroundColor Cyan
& ".\.venv\Scripts\pyinstaller.exe" --noconfirm --clean "packaging\windows\agora.spec"

Write-Host "3/4 - Archive portable" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "release" | Out-Null
Copy-Item "README.md" "release\LISEZ-MOI.md" -Force
Copy-Item "LICENSE" "release\LICENSE.txt" -Force
Copy-Item "dist\Agora.exe" "release\Agora.exe" -Force
if (Test-Path "release\Agora-Windows.zip") { Remove-Item "release\Agora-Windows.zip" -Force }
Compress-Archive -Path "release\Agora.exe", "release\LISEZ-MOI.md", "release\LICENSE.txt" -DestinationPath "release\Agora-Windows.zip" -Force

Write-Host "4/4 - Termine" -ForegroundColor Green
Write-Host "  Executable : $root\dist\Agora.exe"
Write-Host "  Archive    : $root\release\Agora-Windows.zip"
Write-Host "  Lance-le : double-clic sur Agora.exe (l'interface s'ouvre dans le navigateur)."
