@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar.ps1" -SegundoPlano
if errorlevel 1 (
  echo No se pudo iniciar. Revisa el mensaje anterior.
  pause
  exit /b 1
)
echo Abre http://127.0.0.1:5173/
endlocal
