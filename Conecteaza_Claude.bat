@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Conectare Claude - Electric Wall TAI
cd /d "%~dp0"

rem Se foloseste numai abonamentul: cheile lasate de alte programe nu se iau in seama in fereastra asta.
for %%V in (ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL ANTHROPIC_PROFILE CLAUDE_CODE_OAUTH_TOKEN CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_FOUNDRY) do set "%%V="

echo.
echo   CONECTARE CLAUDE
echo   ================
echo   Aici legi aplicatia de contul tau Claude, cu abonamentul tau. O faci o singura data.
echo   Te conectezi in pagina oficiala Claude, din browser. Aplicatia nu cere, nu vede si nu pastreaza parola.
echo.

call :cauta
if defined CLAUDE goto verifica

echo   Pasul 1 din 2: programul oficial Claude Code nu este inca pe calculator.
echo   Il pot instala acum de pe claude.ai (cateva sute de MB).
echo.
choice /c DN /n /m "  Il instalez? Apasa D pentru da sau N pentru nu: "
if not "%errorlevel%"=="1" goto renunt
echo.
echo   Instalez. Dureaza cateva minute si nu se vede nimic intre timp; nu inchide fereastra.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"
call :cauta
if not defined CLAUDE goto lipsa
echo.
echo   Programul este instalat.

:verifica
echo.
call "%CLAUDE%" auth status >nul 2>nul
if not "%errorlevel%"=="0" goto intra
echo   Esti deja conectat:
echo.
call "%CLAUDE%" auth status --text
echo.
choice /c DN /n /m "  Vrei sa te conectezi din nou? Apasa D pentru da sau N pentru nu: "
if not "%errorlevel%"=="1" goto gata

:intra
echo.
echo   Pasul 2 din 2: se deschide browserul. Intra in contul tau Claude si apasa Authorize.
echo   Daca browserul nu se deschide singur, copiaza in el adresa lunga care apare mai jos.
echo   Daca browserul iti arata un cod, copiaza-l, vino aici, apasa click dreapta ca sa-l lipesti si apoi Enter.
echo.
call "%CLAUDE%" auth login
echo.
call "%CLAUDE%" auth status >nul 2>nul
if not "%errorlevel%"=="0" goto neconectat
call "%CLAUDE%" auth status --text

:gata
echo.
echo   Gata, te poti intoarce in aplicatie. Fereastra asta se poate inchide.
goto sfarsit

:renunt
echo.
echo   Bine, nu instalez nimic. Poti porni oricand din nou fisierul asta.
goto sfarsit

:lipsa
echo.
echo   Programul nu s-a instalat. Verifica internetul si porneste din nou fisierul asta.
echo   Daca tot nu merge, trimite-i lui Claude, in conversatie, o poza cu ce scrie mai sus.
goto sfarsit

:neconectat
echo   Conectarea nu s-a terminat. Poti porni oricand din nou fisierul asta.
goto sfarsit

:sfarsit
echo.
pause
endlocal
exit /b 0

rem Cauta programul: instalarea oficiala, WinGet, npm, apoi PATH (fara WindowsApps, unde sta alta aplicatie Claude).
:cauta
set "CLAUDE="
for %%F in ("%USERPROFILE%\.local\bin\claude.exe" "%LOCALAPPDATA%\Microsoft\WinGet\Links\claude.exe" "%APPDATA%\npm\claude.cmd") do if not defined CLAUDE if exist "%%~F" set "CLAUDE=%%~F"
if defined CLAUDE exit /b 0
for /f "delims=" %%F in ('where claude.exe claude.cmd 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined CLAUDE set "CLAUDE=%%F"
exit /b 0
