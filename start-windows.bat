@echo off
setlocal enabledelayedexpansion

echo ====================================
echo Starting Review Agent
echo ====================================
echo.

echo [1/8] Checking uv...
where uv >nul 2>&1
if errorlevel 1 (
    echo [WARN] uv was not found. Falling back to pip.
    echo [TIP] Install uv with: pip install uv
    set USE_UV=0
) else (
    echo [OK] uv found.
    set USE_UV=1
)
echo.

echo [2/8] Checking Python version file...
if exist .python-version (
    set /p PYTHON_VERSION=<.python-version
    if "!PYTHON_VERSION!"=="" (
        echo [WARN] .python-version is empty. Updating to 3.13.
        echo 3.13> .python-version
        set PYTHON_VERSION=3.13
    )
    echo [INFO] .python-version is !PYTHON_VERSION!
    echo !PYTHON_VERSION! | findstr /C:"3.10" >nul
    if not errorlevel 1 (
        echo [WARN] Python 3.10 is not supported by this project. Updating to 3.13.
        echo 3.13> .python-version
    )
) else (
    echo [INFO] Creating .python-version with 3.13.
    echo 3.13> .python-version
)
echo.

echo [3/8] Preparing virtual environment...
if exist .venv\Scripts\python.exe (
    echo [INFO] Existing .venv found.
    if "%USE_UV%"=="1" (
        uv sync 2>nul
        if errorlevel 1 (
            echo [WARN] uv sync failed. Falling back to pip install -e .
            .venv\Scripts\python.exe -m pip install -e . -q
        ) else (
            echo [OK] Dependencies synced with uv.
        )
    ) else (
        .venv\Scripts\python.exe -m pip install -e . -q
    )
) else (
    if "%USE_UV%"=="1" (
        echo [INFO] Creating .venv with uv sync...
        uv sync 2>nul
        if not errorlevel 1 (
            echo [OK] Virtual environment created with uv.
            goto :venv_ready
        )
        echo [WARN] uv sync failed. Falling back to python -m venv.
    )

    echo [INFO] Creating .venv with python -m venv...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        echo [TIP] Install Python 3.11 or newer, then retry.
        pause
        exit /b 1
    )

    echo [INFO] Installing dependencies...
    .venv\Scripts\python.exe -m pip install --upgrade pip -q
    .venv\Scripts\python.exe -m pip install -e . -q
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed.
        pause
        exit /b 1
    )
)

:venv_ready
echo [OK] Python environment is ready.
echo.

set PYTHON_CMD=.venv\Scripts\python.exe

echo [4/8] Starting Milvus with Docker Compose...
docker info >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker Engine is not reachable.
    echo [TIP] Make sure Docker Desktop shows "Engine running", then retry.
    pause
    exit /b 1
)

docker ps --format "{{.Names}}" | findstr "milvus-standalone" >nul 2>&1
if not errorlevel 1 (
    echo [INFO] Milvus is already running.
) else (
    docker compose -f vector-database.yml up -d
    if errorlevel 1 (
        echo [ERROR] Failed to start Docker services.
        echo [TIP] If the error says "failed size validation", clear the failed pull and disable broken registry mirrors.
        echo [TIP] Try: docker pull milvusdb/milvus:v2.5.10
        pause
        exit /b 1
    )
    echo [INFO] Waiting for Milvus to initialize...
    timeout /t 10 /nobreak >nul
)
echo [OK] Milvus step finished.
echo.

echo [5/8] Starting CLS MCP server...
start "CLS MCP Server" /min %PYTHON_CMD% mcp_servers\cls_server.py
timeout /t 2 /nobreak >nul
echo [OK] CLS MCP server started.
echo.

echo [6/8] Starting Monitor MCP server...
start "Monitor MCP Server" /min %PYTHON_CMD% mcp_servers\monitor_server.py
timeout /t 2 /nobreak >nul
echo [OK] Monitor MCP server started.
echo.

echo [7/8] Starting FastAPI server...
start "Review Agent API" %PYTHON_CMD% -m uvicorn app.main:app --host 0.0.0.0 --port 9900
echo [INFO] Waiting for FastAPI to start...
timeout /t 15 /nobreak >nul
echo.

echo [INFO] Checking API health...
curl -s http://localhost:9900/health >nul 2>&1
if errorlevel 1 (
    echo [WARN] Health check failed. The server may still be starting.
) else (
    echo [OK] FastAPI is responding.
    echo.

    echo [8/8] Uploading knowledge files...
    for %%f in (review-docs\*.md) do (
        echo   Uploading: %%~nxf
        curl -s -X POST http://localhost:9900/api/upload -F "file=@%%f" >nul 2>&1
    )
    echo [OK] knowledge upload finished.
)

echo.
echo ====================================
echo Review Agent startup finished
echo ====================================
echo Web: http://localhost:9900
echo API docs: http://localhost:9900/docs
echo.
echo Logs:
echo   - FastAPI: logs\app_*.log
echo   - CLS MCP: type mcp_cls.log
echo   - Monitor MCP: type mcp_monitor.log
echo Stop services with: stop-windows.bat
echo ====================================
pause

