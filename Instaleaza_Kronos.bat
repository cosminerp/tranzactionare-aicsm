@echo off
chcp 65001 >nul
title Pariu AI - instalare Kronos
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Porneste intai aplicatia o data cu Porneste.bat, apoi ruleaza din nou acest fisier.
  pause
  exit /b
)
".venv\Scripts\python.exe" -m pariuai.instalare_kronos
pause
