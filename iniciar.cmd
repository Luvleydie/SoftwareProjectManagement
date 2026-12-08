@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar.ps1" -SegundoPlano -AbrirNavegador
if errorlevel 1 (
  echo No se pudo iniciar. Revisa el mensaje anterior.
  pause
  exit /b 1
)
endlocal
