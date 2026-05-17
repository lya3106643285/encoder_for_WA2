@echo off
setlocal

cd /d "%~dp0\.."

where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher "py" was not found. Install Python 3 for Windows first.
  exit /b 1
)

py -3 -m venv .venv-build
if errorlevel 1 exit /b 1

.venv-build\Scripts\python.exe -m pip install --upgrade pip pyinstaller
if errorlevel 1 exit /b 1

.venv-build\Scripts\python.exe build\package.py --clean
if errorlevel 1 exit /b 1

echo.
echo Windows executables were written to dist\
echo   dist\pseudo-sjis-build.exe
echo   dist\pseudo-sjis-debuild.exe

endlocal
