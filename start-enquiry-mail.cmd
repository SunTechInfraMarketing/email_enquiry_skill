@echo off
rem Starts Enquiry Mail. Keep the window open while you use it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run install-enquiry-mail.cmd first.
  pause
  exit /b 1
)
title Enquiry Mail
".venv\Scripts\python.exe" -X utf8 -m enquiry_mail serve
if not defined ENQUIRY_MAIL_NO_PAUSE pause
