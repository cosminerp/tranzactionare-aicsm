@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
(
  echo @echo off
  echo cd /d "%~dp0"
  echo start "AITrading" /min cmd /c Porneste.bat
) > "%STARTUP%\AITrading.bat"
echo Gata: AITrading va porni singur la fiecare pornire a calculatorului.
echo Pentru a anula, sterge fisierul AITrading.bat din: %STARTUP%
pause
