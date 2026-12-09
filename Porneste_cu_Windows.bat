@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
(
  echo @echo off
  echo cd /d "%~dp0"
  echo start "Pariu AI" /min cmd /c Porneste.bat
) > "%STARTUP%\PariuAI.bat"
echo Gata: Pariu AI va porni singur la fiecare pornire a calculatorului.
echo Pentru a anula, sterge fisierul PariuAI.bat din: %STARTUP%
pause
