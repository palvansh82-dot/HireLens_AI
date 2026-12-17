@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment not found. Run START_HIRELENS.bat once first.
  pause
  exit /b 1
)
echo Running HireLens AI automated tests...
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 (
  echo.
  echo One or more tests failed. Copy the full output when asking for help.
  pause
  exit /b 1
)
echo.
echo All automated tests passed.
pause
