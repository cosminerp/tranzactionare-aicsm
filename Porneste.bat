@echo off
chcp 65001 >nul
title AITrading
cd /d "%~dp0"

rem Fisierele temporare si cache-ul de instalare stau pe D (C este aproape plin), dar IN AFARA proiectului:
rem testele supraveghetorului copiaza tot proiectul intr-un folder temporar, care nu are voie sa fie in proiect.
if not exist "D:\AITrading_lucru\temp" mkdir "D:\AITrading_lucru\temp"
set "TEMP=D:\AITrading_lucru\temp"
set "TMP=D:\AITrading_lucru\temp"
set "PIP_CACHE_DIR=D:\AITrading_lucru\pipcache"

rem Folosim Python 3.12 (toate componentele au versiuni gata compilate pentru el)
py -3.12 --version >nul 2>nul && goto have_python
echo Instalez Python 3.12 prin winget...
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
py -3.12 --version >nul 2>nul && goto have_python
echo.
echo Nu am putut instala Python automat. Instaleaza Python 3.12 de pe python.org si porneste din nou.
pause
exit /b

:have_python
if exist ".venv\Scripts\python.exe" goto check_deps
echo Prima pornire: pregatesc aplicatia, dureaza cateva minute...
py -3.12 -m venv .venv

:check_deps
if exist ".venv\instalat.txt" fc /b requirements.txt ".venv\instalat.txt" >nul 2>nul && goto run
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Instalarea componentelor a esuat. Verifica internetul si porneste din nou.
  pause
  exit /b
)
copy /y requirements.txt ".venv\instalat.txt" >nul

:run
echo AITrading porneste. Interfata se deschide in browser la http://127.0.0.1:8765
echo Lasa aceasta fereastra deschisa cat timp vrei ca robotul sa lucreze.
".venv\Scripts\python.exe" run.py
pause
