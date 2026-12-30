@echo off
rem make-input.bat "Super Mario 64 (US).z64" "DOOM.WAD"
if "%~2"=="" (
  echo make-input.bat "C:\path\Super Mario 64 (US).z64" "C:\path\DOOM.WAD"
  exit /b 2
)
"%~dp0python\python.exe" -X utf8 "%~dp0builder\tools\build.py" --rom "%~1" --wad "%~2" --program "%~dp0program" --out "%~dp0input" --pads
