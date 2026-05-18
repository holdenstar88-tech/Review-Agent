@echo off
setlocal

echo ====================================
echo Stopping Review Agent
echo ====================================
echo.

echo [1/4] Stopping FastAPI server...
taskkill /FI "WINDOWTITLE eq Review Agent API*" /F >nul 2>&1
if errorlevel 1 (
    echo [INFO] FastAPI window was not found.
) else (
    echo [OK] FastAPI server stopped.
)
echo.

echo [2/4] Stopping CLS MCP server...
taskkill /FI "WINDOWTITLE eq CLS MCP Server*" /F >nul 2>&1
if errorlevel 1 (
    echo [INFO] CLS MCP window was not found.
) else (
    echo [OK] CLS MCP server stopped.
)
echo.

echo [3/4] Stopping Monitor MCP server...
taskkill /FI "WINDOWTITLE eq Monitor MCP Server*" /F >nul 2>&1
if errorlevel 1 (
    echo [INFO] Monitor MCP window was not found.
) else (
    echo [OK] Monitor MCP server stopped.
)
echo.

echo [4/4] Stopping Milvus Docker services...
docker ps --format "{{.Names}}" | findstr "milvus" >nul 2>&1
if not errorlevel 1 (
    docker compose -f vector-database.yml down
    if errorlevel 1 (
        echo [ERROR] Failed to stop Docker services.
    ) else (
        echo [OK] Milvus Docker services stopped.
    )
) else (
    echo [INFO] Milvus Docker services were not found.
)
echo.

echo ====================================
echo Review Agent stop finished
echo ====================================
echo.
echo To remove Docker volumes too, run:
echo   docker compose -f vector-database.yml down -v
echo.
pause

