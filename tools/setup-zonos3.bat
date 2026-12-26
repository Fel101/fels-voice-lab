@echo off
rem Installs ZONOS3-Mini, which clones a voice from a recording without its transcript on the CPU, into out\zonos3 (a 1.2 GB download). Pass --dry-run to see the plan without changing anything.
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" tools\install_zonos3.py %*
pause
