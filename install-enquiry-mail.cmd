@echo off
rem Sets up Enquiry Mail in this folder. Safe to run again, for example after an update.
setlocal
cd /d "%~dp0"
set "PY="
for %%v in (3.12 3.13 3.14 3.11) do if not defined PY (
  py -%%v -c "import venv" >nul 2>&1 && set "PY=py -%%v"
)
if not defined PY (
  python -c "import sys, venv; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ and run this again.
  goto failed
)
echo Setting up. This can take five minutes.
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e "backend[claude]" || goto failed
".venv\Scripts\python.exe" -m enquiry_mail --version || goto failed
echo.
echo Done. Now double-click start-enquiry-mail.cmd.
if not defined ENQUIRY_MAIL_NO_PAUSE pause
exit /b 0
:failed
echo.
echo The setup did not finish. The message above says why.
if not defined ENQUIRY_MAIL_NO_PAUSE pause
exit /b 1
