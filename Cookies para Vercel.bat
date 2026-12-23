@echo off
chcp 65001 >nul
title Ressoa - cookies para o Vercel
set VENV=%USERPROFILE%\.ytdl-venv
set PY=python
if exist "%VENV%\Scripts\python.exe" set PY="%VENV%\Scripts\python.exe"

%PY% "%~dp0filtrar_cookies.py" "%~dp0cookies.txt" && notepad "%~dp0cookies_youtube.txt"
pause
