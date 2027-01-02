@echo off
rem Shows a code that connects the Chrome extension to Enquiry Mail on this computer.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run install-enquiry-mail.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m enquiry_mail pair
pause
