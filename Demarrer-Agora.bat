@echo off
rem Double-clique ce fichier pour lancer Agora sur Windows (Python 3.10+ requis).
rem Pour un vrai .exe sans Python : packaging\windows\build_windows.ps1
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python n'est pas installe.
  echo Installe-le depuis https://www.python.org/downloads/ ^(coche "Add python.exe to PATH"^),
  echo puis relance ce fichier.
  pause
  exit /b 1
)

python -c "import fastapi, uvicorn, httpx, pydantic" >nul 2>nul
if errorlevel 1 (
  echo Installation des dependances, une seule fois...
  python -m pip install --user --quiet fastapi "uvicorn[standard]" httpx pydantic
)

echo Demarrage d'Agora...
python -m agora
pause
