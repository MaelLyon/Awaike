@echo off
rem Installe Awaike au premier lancement, puis ouvre le tableau de bord. Options : lancer.cmd --demo, --port 8800
setlocal
cd /d "%~dp0"
if not exist .venv\pret (
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
  if errorlevel 1 goto python
  .venv\Scripts\python -m pip install --disable-pip-version-check -r debat\requirements.txt || goto echec
  echo ok> .venv\pret
)
.venv\Scripts\python -X utf8 -m awaike local --ouvrir %*
if errorlevel 1 pause
exit /b
:python
echo Python 3.10 ou plus est necessaire : https://www.python.org/downloads/
:echec
pause
exit /b 1
