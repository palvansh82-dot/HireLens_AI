@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating HireLens AI virtual environment...
  py -3.14 -m venv .venv
  if errorlevel 1 (
    echo Could not create a Python 3.14 environment. Install Python 3.12 and change py -3.14 to py -3.12 in this file.
    pause
    exit /b 1
  )
)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Created .env. Add your Gemini API key there to enable AI writing suggestions.
)
echo Installing or checking required libraries...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check your Python version and internet connection.
  pause
  exit /b 1
)
echo Starting HireLens AI at http://127.0.0.1:5000
".venv\Scripts\python.exe" -m flask --app app run --debug
pause
