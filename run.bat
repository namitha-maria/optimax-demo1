@echo off
title NL-SQL System Launcher

echo =====================================
echo Starting NL -> SQL System...
echo =====================================

REM ------------------------------
REM Start Backend
REM ------------------------------

echo Starting FastAPI backend...

start cmd /k "cd /d C:\Users\Namitha Maria Joseph\Desktop\nlsql && venv\Scripts\activate && uvicorn main:app --reload"

timeout /t 5 >nul

REM ------------------------------
REM Start Angular Frontend
REM ------------------------------

echo Starting Angular frontend...

start cmd /k "cd /d C:\Users\Namitha Maria Joseph\Desktop\nlsql\sql-chat-frontend && ng serve"

timeout /t 5 >nul

REM ------------------------------
REM Open Browser
REM ------------------------------

start http://localhost:4200

echo =====================================
echo System Started!
echo =====================================

pause
