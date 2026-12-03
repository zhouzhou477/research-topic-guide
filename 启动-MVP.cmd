@echo off
setlocal
cd /d "%~dp0"
if not exist "app.py" goto missing
python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>nul
if errorlevel 1 goto pythonmissing
python -c "import flask, pypdf" >nul 2>nul
if errorlevel 1 goto venv
python app.py
goto done
:venv
if exist ".venv\Scripts\python.exe" goto checkvenv
python -m venv .venv
if errorlevel 1 goto failed
:checkvenv
".venv\Scripts\python.exe" -c "import flask, pypdf" >nul 2>nul
if not errorlevel 1 goto runvenv
echo Installing the dependencies listed in requirements.txt...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:runvenv
".venv\Scripts\python.exe" app.py
goto done
:missing
echo Extract the entire ZIP into one folder before starting.
goto failed
:pythonmissing
echo Python 3.10 or later is required and must be available as the python command.
goto failed
:done
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
