@echo off
rem Hi-TESS 서버 콘솔(계획 81) - 창 하나로 WorkBench 와 LogBook 서버를 켜고 본다.
rem   - 두 서버의 관리 프로그램(server_manager.py)을 창 없이(--hidden) 띄우고 상태를 한 창에 보인다.
rem   - 이 창을 닫아도 서버는 계속 돈다. WorkBench 경로는 backend\server_console\console.local.json.
rem   - 옛 방식(Logbook_Server.bat, HiTESS_Server.bat 를 따로 실행)도 그대로 쓸 수 있다.
rem   - chcp 를 넣지 말 것: 파일을 읽는 도중 코드 페이지가 바뀌어 뒤 줄을 엇갈려 읽는다(2026-12-07).

cd /d "%~dp0backend"
set PYTHONW=%~dp0backend\.venv\Scripts\pythonw.exe

if not exist "%PYTHONW%" (
    echo [X] 가상환경이 없습니다: %PYTHONW%
    pause
    exit /b 1
)

start "" "%PYTHONW%" -m server_console %*
