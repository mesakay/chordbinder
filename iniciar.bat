@echo off
chcp 65001 >nul
title ChordBinder
cd /d "%~dp0"
set "MARK=.venv\installed-0.3.5"
if exist "%MARK%" goto run
echo Preparando ChordBinder por primera vez (tarda un par de minutos)...
where py >nul 2>nul && (set "PY=py") || (set "PY=python")
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || goto nopython
)
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -e . || goto fail
echo ok> "%MARK%"
:run
echo Abriendo ChordBinder en el navegador. Para cerrarlo, cerra esta ventana.
".venv\Scripts\python.exe" -m chordbinder web
goto :eof
:nopython
echo.
echo No encontre Python. Instalalo desde https://www.python.org/downloads/
echo (tilda "Add Python to PATH") y volve a abrir este archivo.
pause
goto :eof
:fail
echo.
echo Algo fallo al instalar. Copia este mensaje y mandaselo a quien te ayuda.
pause
