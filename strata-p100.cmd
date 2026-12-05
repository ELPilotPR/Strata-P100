@echo off
setlocal
set "PY=%~dp0runtime\python\python.exe"
if not exist "%PY%" set "PY=%~dp0..\strata-p100\runtime\python\python.exe"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\Programs\Strata\control\python\python.exe"
if not exist "%PY%" (
  echo No se encuentra el runtime Python de Strata: "%PY%" 1>&2
  exit /b 1
)
"%PY%" -B "%~dp0pascal\pascal.py" %*
exit /b %ERRORLEVEL%
