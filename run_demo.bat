@echo off
REM Quick demo script for Domino AI - Windows

echo.
echo ================================
echo Domino AI - Live Demo Setup
echo ================================
echo.

REM Check Python
where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Please install Python 3.12+
    exit /b 1
)

REM Check if venv exists
if not exist ".venv" (
    echo Creating virtual environment...
    python -m venv .venv
)

REM Activate venv
call .venv\Scripts\activate.bat

REM Install dependencies if needed
python -c "import fastapi" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    pip install -e . >nul
)

REM Check .env
if not exist ".env" (
    echo.
    echo ERROR: .env file not found!
    echo.
    echo Please create .env file with:
    echo   LIGHTNING_API_KEY=your_key_here
    echo   SEC_USER_AGENT=Your Name your.email@example.com
    echo.
    echo Copy from .env.example:
    copy .env.example .env >nul
    echo   Created .env file. Please edit it with your credentials.
    exit /b 1
)

echo.
echo Starting Domino AI Backend...
echo.
echo Backend will run at: http://localhost:8000
echo Swagger UI at:       http://localhost:8000/docs
echo.

REM Run the backend API
python -m uvicorn api:app --host 0.0.0.0 --port 8000 --reload
