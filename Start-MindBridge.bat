@echo off
chcp 65001 >nul
setlocal

set "PROJECT_DIR=D:\job_project\MindBridge(1)\mindbridge-py 0612\mindbridge-py 3"
set "URL=http://127.0.0.1:8080/"
set "HEALTH_URL=http://127.0.0.1:8080/actuator/health"

echo.
echo ==========================================
echo  MindBridge one-click startup
echo ==========================================
echo.

if not exist "%PROJECT_DIR%\docker-compose.yml" (
  echo [ERROR] Cannot find docker-compose.yml:
  echo         "%PROJECT_DIR%\docker-compose.yml"
  pause
  exit /b 1
)

where docker >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Docker command was not found. Please install Docker Desktop first.
  pause
  exit /b 1
)

set "COMPOSE_CMD="
where docker-compose >nul 2>nul
if not errorlevel 1 (
  set "COMPOSE_CMD=docker-compose"
) else (
  docker compose version >nul 2>nul
  if not errorlevel 1 (
    set "COMPOSE_CMD=docker compose"
  )
)
if not defined COMPOSE_CMD (
  echo [ERROR] Docker Compose was not found.
  echo         Install Docker Desktop with Compose v2, or install docker-compose.
  pause
  exit /b 1
)

docker ps >nul 2>nul
if errorlevel 1 (
  echo [INFO] Docker Engine is not ready. Starting Docker Desktop...
  if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" (
    start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
  ) else (
    echo [WARN] Docker Desktop executable was not found in the default path.
    echo        Please start Docker Desktop manually.
  )
)

echo [INFO] Waiting for Docker Engine...
set /a WAIT_SECONDS=0
:wait_docker
docker ps >nul 2>nul
if not errorlevel 1 goto docker_ready
set /a WAIT_SECONDS+=5
if %WAIT_SECONDS% GEQ 300 (
  echo [ERROR] Docker Engine did not become ready within 300 seconds.
  echo         Please open Docker Desktop and try again.
  pause
  exit /b 1
)
timeout /t 5 /nobreak >nul
goto wait_docker

:docker_ready
echo [OK] Docker Engine is ready.
echo [INFO] Starting MindBridge services with Bailian/OpenAI-compatible provider...
cd /d "%PROJECT_DIR%"
findstr /R /C:"^OPENAI_API_KEY=$" "%PROJECT_DIR%\.env" >nul 2>nul
if not errorlevel 1 (
  echo [WARN] OPENAI_API_KEY is empty in .env.
  echo        Fill your Aliyun Bailian API Key before using chat or rebuilding vectors.
)
%COMPOSE_CMD% up -d --build mysql redis app
if errorlevel 1 (
  echo [ERROR] Failed to start MindBridge services.
  pause
  exit /b 1
)

echo [INFO] Waiting for MindBridge health check...
set /a HEALTH_SECONDS=0
:wait_health
curl.exe -fsS "%HEALTH_URL%" >nul 2>nul
if not errorlevel 1 goto healthy
set /a HEALTH_SECONDS+=5
if %HEALTH_SECONDS% GEQ 180 (
  echo [WARN] Services started, but the app health check is not ready yet.
  echo        You can inspect status with:
  echo        %COMPOSE_CMD% ps
  echo        docker logs --tail 100 mindbridge-py3-app-1
  pause
  exit /b 0
)
timeout /t 5 /nobreak >nul
goto wait_health

:healthy
echo [OK] MindBridge is running.
echo.
echo Open this URL in your browser:
echo %URL%
echo.
echo Student:  student / student123
echo Teacher:  admin   / admin123
echo.
start "" "%URL%"
pause
