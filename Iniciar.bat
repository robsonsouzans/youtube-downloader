@echo off
chcp 65001 >nul
title Ressoa
set VENV=%USERPROFILE%\.ytdl-venv

where ffmpeg >nul 2>nul || (
  if not exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*" (
    echo Instalando FFmpeg...
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements --silent
  )
)

if not exist "%VENV%\Scripts\python.exe" (
  echo Criando ambiente Python...
  py -3 -m venv "%VENV%" || python -m venv "%VENV%"
)

echo Atualizando dependencias...
"%VENV%\Scripts\python.exe" -m pip install -q -U -r "%~dp0requirements.txt"

echo Abrindo Ressoa em http://127.0.0.1:5000 ...
"%VENV%\Scripts\python.exe" "%~dp0app.py"
pause
