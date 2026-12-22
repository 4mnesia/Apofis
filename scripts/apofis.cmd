@echo off
rem Lanzador de la CLI para Windows: usa el lanzador "py" de Python y, si no está, "python"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0apofis.py" %*
) else (
  python "%~dp0apofis.py" %*
)
exit /b %errorlevel%
