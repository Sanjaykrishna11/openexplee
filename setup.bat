@echo off
setlocal EnableDelayedExpansion
title OpenExplee - One Click Setup
cd /d "%~dp0"

REM ============================================================
REM   OpenExplee - one-click setup (Windows)
REM
REM   Default (fast):  setup.bat
REM     Python check -> app environment -> requirements -> start
REM     the app -> open http://localhost:8000 in your browser.
REM     Nothing else is installed.
REM
REM   Optional extras (only when you ask for them):
REM     setup.bat --with-clis
REM       Also install the AI CLI toolchain: Node.js LTS, Git,
REM       the npm CLIs (Claude Code, Codex, OpenCode, Gemini CLI,
REM       Kilo Code, Qwen Code, Muse CLI, Continue),
REM       Goose and Antigravity. Kiro CLI is a manual install
REM       (https://kiro.dev) - the script prints the note.
REM     setup.bat --with-aider
REM       Also install Aider, into an ISOLATED .venv-aider
REM       environment. Aider is never installed into the app
REM       .venv. (You can also install it later from inside the
REM       app, on the Connect Accounts page.)
REM
REM   Every step first checks what is already installed and
REM   skips it - nothing already on your PC is changed.
REM ============================================================

set "WITH_CLIS="
set "WITH_AIDER="
:parse_args
if "%~1"=="" goto :args_done
if /i "%~1"=="--with-clis" set "WITH_CLIS=1"
if /i "%~1"=="--with-aider" set "WITH_AIDER=1"
shift
goto :parse_args
:args_done

echo ============================================================
echo   OpenExplee - One Click Setup
echo   First it checks what is already installed.
echo   Anything already installed is SKIPPED, never changed.
echo ============================================================
echo.

set "SUMMARY="

REM ================= Config file (.env) =================
if not exist ".env" (
  if exist ".env.example" copy /y ".env.example" ".env" >nul
  echo   Created the config file (.env).
) else (
  echo   Config file (.env) already exists - SKIP
)

REM ================= Port: env var, then .env, then 8000 =================
set "PORT="
if defined OPENEXPLEE_PORT set "PORT=%OPENEXPLEE_PORT%"
if not defined PORT (
  if exist ".env" (
    for /f "tokens=2 delims==" %%B in ('findstr /b /c:"OPENEXPLEE_PORT=" ".env" 2^>nul') do set "PORT=%%B"
  )
)
if not defined PORT set "PORT=8000"
for /f "tokens=* delims= " %%X in ("!PORT!") do set "PORT=%%X"
set "OPENEXPLEE_PORT=!PORT!"
set "APP_URL=http://localhost:!PORT!"
set "HEALTH_URL=http://localhost:!PORT!/api/system/health"

REM ================= 0) App already running? =================
call :check_health
if "!HEALTH!"=="200" (
  echo OpenExplee is already running.
  echo Opening it in your browser: %APP_URL%
  start "" "%APP_URL%"
  echo.
  echo Done. You can close this window.
  pause
  exit /b 0
)
if "!HEALTH!"=="other" (
  echo [ERROR] Port !PORT! is being used by another program,
  echo         and that program is not OpenExplee. Close that
  echo         program, then run this file again. Or set a
  echo         different port first, for example:
  echo           set OPENEXPLEE_PORT=8001
  pause
  exit /b 1
)

REM ================= 1) Python (3.12 or ANY newer version) =================
echo [Step 1] Checking Python...
call :find_python
if defined PYEXE (
  for /f "delims=" %%V in ('!PYEXE! --version 2^>^&1') do set "PYVER=%%V"
  echo   Already installed - SKIP: !PYVER!  (!PYEXE!)
  set "SUMMARY=!SUMMARY!  Python (!PYVER!) ... already installed, skipped\n"
  goto :python_done
)
echo   Python 3.12+ was not found - installing it now...
where winget >nul 2>&1
if !errorlevel!==0 (
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements
  call :refresh_path
  call :find_python
)
if not defined PYEXE (
  set "PY_INSTALLER=%TEMP%\python-3.12.10-amd64.exe"
  echo   Downloading Python from python.org...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%PY_INSTALLER%'"
  if exist "!PY_INSTALLER!" (
    echo   Installing Python (it adds itself to PATH)...
    "!PY_INSTALLER!" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_pip=1 Include_test=0
    call :refresh_path
    call :find_python
  )
)
if not defined PYEXE (
  echo [ERROR] Python could not be installed.
  echo Check your internet connection and run this file again,
  echo or install Python yourself from:
  echo https://www.python.org  (tick "Add Python to PATH" during install)
  pause
  exit /b 1
)
for /f "delims=" %%V in ('!PYEXE! --version 2^>^&1') do set "PYVER=%%V"
echo   Installed: !PYVER!
set "SUMMARY=!SUMMARY!  Python (!PYVER!) ... installed\n"
:python_done
echo.

REM ================= Optional: AI CLI toolchain (--with-clis) =================
if not defined WITH_CLIS (
  echo [Optional] AI CLI toolchain SKIPPED.
  echo   The app does not need it to run. To install Node.js,
  echo   Git and the AI CLIs as well, run:  setup.bat --with-clis
  echo   You can also install any single tool later from inside
  echo   the app, on the Connect Accounts page.
  set "SUMMARY=!SUMMARY!  AI CLI toolchain ... skipped (run setup.bat --with-clis to install)\n"
  goto :toolchain_done
)
echo [Optional] Installing the AI CLI toolchain (--with-clis)...
echo.

REM ---- Node.js LTS (needed for the npm CLIs) ----
echo Node.js: checking...
set "NODE_OK="
where node >nul 2>&1 && (
  node -e "process.exit(parseInt(process.versions.node.split('.')[0])>=18?0:1)" >nul 2>&1 && set "NODE_OK=1"
)
if defined NODE_OK (
  for /f "delims=" %%V in ('node --version') do set "NODEVER=%%V"
  echo   Already installed - SKIP: Node !NODEVER!
  set "SUMMARY=!SUMMARY!  Node.js (!NODEVER!) ... already installed, skipped\n"
  goto :node_done
)
echo   Node.js was not found - installing it now...
where winget >nul 2>&1
if !errorlevel!==0 (
  winget install -e --id OpenJS.NodeJS.LTS --scope user --silent --accept-source-agreements --accept-package-agreements
  call :refresh_path
)
where node >nul 2>&1
if !errorlevel! neq 0 (
  set "NODE_MSI=%TEMP%\node-v22.14.0-x64.msi"
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://nodejs.org/dist/v22.14.0/node-v22.14.0-x64.msi' -OutFile '%NODE_MSI%'"
  if exist "!NODE_MSI!" (
    msiexec /i "!NODE_MSI!" /quiet /norestart
    call :refresh_path
  )
)
where node >nul 2>&1
if !errorlevel!==0 (
  for /f "delims=" %%V in ('node --version') do set "NODEVER=%%V"
  echo   Installed: Node !NODEVER!
  set "SUMMARY=!SUMMARY!  Node.js (!NODEVER!) ... installed\n"
) else (
  echo   [WARN] Node.js could not be installed - the CLI tools
  echo          will be skipped, but the app will still run.
  echo          You can install it later from https://nodejs.org
  set "SUMMARY=!SUMMARY!  Node.js ... FAILED (CLI tools skipped)\n"
)
:node_done
echo.

REM ---- Git ----
echo Git: checking...
where git >nul 2>&1
if !errorlevel!==0 (
  for /f "delims=" %%V in ('git --version') do set "GITVER=%%V"
  echo   Already installed - SKIP: !GITVER!
  set "SUMMARY=!SUMMARY!  Git ... already installed, skipped\n"
) else (
  where winget >nul 2>&1
  if !errorlevel!==0 (
    winget install -e --id Git.Git --scope user --silent --accept-source-agreements --accept-package-agreements
    call :refresh_path
  )
  where git >nul 2>&1
  if !errorlevel!==0 (
    echo   Installed: Git
    set "SUMMARY=!SUMMARY!  Git ... installed\n"
  ) else (
    echo   [WARN] Git could not be installed (it is optional - the app will still run).
    set "SUMMARY=!SUMMARY!  Git ... FAILED (optional)\n"
  )
)
echo.

REM ---- npm CLI tools (installed ones are skipped) ----
echo AI CLI tools: checking (installed ones are skipped)...
where npm >nul 2>&1
if !errorlevel! neq 0 (
  echo   npm was not found - skipping all npm CLI tools.
  set "SUMMARY=!SUMMARY!  CLI tools ... skipped (no npm)\n"
  goto :cli_done
)
call :npm_tool "Claude Code"  "claude"   "@anthropic-ai/claude-code"
call :npm_tool "Codex"        "codex"    "@openai/codex"
call :npm_tool "OpenCode"     "opencode" "opencode-ai"
call :npm_tool "Gemini CLI"   "gemini"   "@google/gemini-cli"
call :npm_tool "Kilo Code"    "kilo"     "@kilocode/cli"
call :npm_tool "Qwen Code"    "qwen"     "@qwen-code/qwen-code"
call :npm_tool "Copilot CLI"  "copilot"  "@github/copilot"
call :npm_tool "Continue"     "cn"       "@continuedev/cli"

REM Goose (official script)
where goose >nul 2>&1
if !errorlevel!==0 (
  echo   Already installed - SKIP: Goose
  set "SUMMARY=!SUMMARY!  Goose ... already installed, skipped\n"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://github.com/block/goose/releases/download/stable/download_cli.ps1' -OutFile '%TEMP%\goose_install.ps1'; & '%TEMP%\goose_install.ps1'" >nul 2>&1
  call :refresh_path
  where goose >nul 2>&1
  if !errorlevel!==0 (
    echo   Installed: Goose
    set "SUMMARY=!SUMMARY!  Goose ... installed\n"
  ) else (
    echo   [WARN] Goose could not be installed (optional).
    set "SUMMARY=!SUMMARY!  Goose ... FAILED (optional)\n"
  )
)

REM Antigravity CLI (agy) - official install script
where agy >nul 2>&1
if !errorlevel!==0 (
  echo   Already installed - SKIP: Antigravity
  set "SUMMARY=!SUMMARY!  Antigravity ... already installed, skipped\n"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://antigravity.google/cli/install.ps1' -OutFile '%TEMP%\agy_install.ps1'; & '%TEMP%\agy_install.ps1'" >nul 2>&1
  call :refresh_path
  where agy >nul 2>&1
  if !errorlevel!==0 (
    echo   Installed: Antigravity
    set "SUMMARY=!SUMMARY!  Antigravity ... installed\n"
  ) else (
    echo   [WARN] Antigravity could not be installed automatically.
    echo          Manual install: https://antigravity.google  (install the app - the CLI comes with it)
    set "SUMMARY=!SUMMARY!  Antigravity ... MANUAL (antigravity.google)\n"
  )
)

REM Kiro CLI - winget, otherwise a manual note
where kiro-cli >nul 2>&1
if !errorlevel!==0 (
  echo   Already installed - SKIP: Kiro CLI
  set "SUMMARY=!SUMMARY!  Kiro CLI ... already installed, skipped\n"
) else (
  where winget >nul 2>&1
  if !errorlevel!==0 winget install -e --id Amazon.KiroCLI --scope user --silent --accept-source-agreements --accept-package-agreements >nul 2>&1
  call :refresh_path
  where kiro-cli >nul 2>&1
  if !errorlevel!==0 (
    echo   Installed: Kiro CLI
    set "SUMMARY=!SUMMARY!  Kiro CLI ... installed\n"
  ) else (
    echo   [NOTE] Kiro CLI needs a manual install: https://kiro.dev
    set "SUMMARY=!SUMMARY!  Kiro CLI ... MANUAL (kiro.dev)\n"
  )
)
:cli_done
echo.
:toolchain_done

REM ================= 2) App environment + requirements =================
echo [Step 2] Setting up the app...
if exist ".venv\Scripts\python.exe" (
  .venv\Scripts\python.exe -c "import sys" >nul 2>&1
  if !errorlevel!==0 (
    echo   App environment already exists - SKIP (it is not changed)
  ) else (
    echo   The old app environment is broken - creating a fresh one...
    rmdir /s /q .venv
    !PYEXE! -m venv .venv
  )
) else (
  echo   Creating the app environment (using !PYEXE!)...
  !PYEXE! -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] The app environment could not be created.
  pause
  exit /b 1
)
set "VPY=.venv\Scripts\python.exe"

set "STAMP=.venv\.req-stamp"
set "NEED_INSTALL=1"
if exist "!STAMP!" fc /b "requirements.txt" "!STAMP!" >nul 2>&1 && set "NEED_INSTALL=0"
if "!NEED_INSTALL!"=="0" (
  echo   Requirements already installed - SKIP
) else (
  echo   Installing requirements (the first time takes a little while)...
  "!VPY!" -m pip install --upgrade pip
  "!VPY!" -m pip install -r requirements.txt
  if !errorlevel! neq 0 (
    echo [ERROR] Requirements failed to install. Check your internet connection and run this file again.
    pause
    exit /b 1
  )
  copy /y "requirements.txt" "!STAMP!" >nul
)
echo.

REM ================= Optional: Aider (--with-aider, isolated) =================
REM Aider is NEVER installed into the app .venv. Opt-in only, into
REM its own .venv-aider environment, so its dependencies can never
REM break the app. Without the flag it is skipped here - it can
REM also be installed later from the app's Connect Accounts page.
if not defined WITH_AIDER (
  echo [Optional] Aider SKIPPED.
  echo   To install it (isolated, in .venv-aider), run:
  echo     setup.bat --with-aider
  echo   Or use the Install button on the Connect Accounts page.
  set "SUMMARY=!SUMMARY!  Aider ... skipped (isolated .venv-aider; setup.bat --with-aider or the in-app Install button)\n"
  goto :aider_done
)
echo [Optional] Installing Aider into its isolated .venv-aider environment...
if exist ".venv-aider\Scripts\aider.exe" (
  echo   Already installed - SKIP: Aider (.venv-aider)
  set "SUMMARY=!SUMMARY!  Aider (.venv-aider) ... already installed, skipped\n"
  goto :aider_done
)
if not exist ".venv-aider\Scripts\python.exe" (
  !PYEXE! -m venv .venv-aider
)
if not exist ".venv-aider\Scripts\python.exe" (
  echo   [WARN] The .venv-aider environment could not be created - Aider skipped (optional).
  set "SUMMARY=!SUMMARY!  Aider (.venv-aider) ... FAILED (optional)\n"
  goto :aider_done
)
".venv-aider\Scripts\python.exe" -m pip install aider-chat >nul 2>&1
if exist ".venv-aider\Scripts\aider.exe" (
  echo   Installed: Aider (.venv-aider)
  set "SUMMARY=!SUMMARY!  Aider (.venv-aider) ... installed\n"
) else (
  echo   [WARN] Aider could not be installed (optional).
  set "SUMMARY=!SUMMARY!  Aider (.venv-aider) ... FAILED (optional)\n"
)
:aider_done
echo.

REM ================= 3) Start the app =================
echo [Step 3] Starting OpenExplee...
start "OpenExplee Server" /min "!VPY!" run.py
set /a TRIES=0
:wait_loop
timeout /t 2 /nobreak >nul
call :check_health
if "!HEALTH!"=="200" goto :up
set /a TRIES+=1
if !TRIES! geq 30 (
  echo [ERROR] The app did not start. Run this command in this folder to see the error:
  echo   .venv\Scripts\python.exe run.py
  pause
  exit /b 1
)
goto :wait_loop

:up
echo.
echo ============================================================
echo   SUMMARY - what happened:
echo !SUMMARY!
echo ============================================================
echo.
echo ============================================================
echo   OpenExplee IS RUNNING
echo   This link will open in your browser:
echo.
echo        %APP_URL%
echo.
echo   Next step: go to Connect Accounts and click Connect on
echo   Antigravity / Codex / Kilo / OpenCode - a browser window
echo   opens for the login, and the account connects as soon as
echo   you finish signing in.
echo ============================================================
start "" "%APP_URL%"
echo.
echo The server is running in its own small window - keep that
echo window open while you use OpenExplee. You can close this
echo window.
pause
exit /b 0

REM ================= subroutines =================

:npm_tool
REM %~1 display name, %~2 command, %~3 npm package
where %~2 >nul 2>&1
if !errorlevel!==0 (
  echo   Already installed - SKIP: %~1
  set "SUMMARY=!SUMMARY!  %~1 ... already installed, skipped\n"
  goto :eof
)
echo   Installing: %~1 ...
call npm install -g %~3 >nul 2>&1
call :refresh_path
where %~2 >nul 2>&1
if !errorlevel!==0 (
  echo   Installed: %~1
  set "SUMMARY=!SUMMARY!  %~1 ... installed\n"
) else (
  echo   [WARN] %~1 could not be installed. Manual: npm install -g %~3
  set "SUMMARY=!SUMMARY!  %~1 ... FAILED (manual: npm i -g %~3)\n"
)
goto :eof

:find_python
REM Any Python 3.12 or NEWER - the newest version is tried first.
REM Whatever is installed is used as-is; Python is never downgraded.
set "PYEXE="
for %%V in (3.14 3.13 3.12) do (
  if not defined PYEXE (
    py -%%V -c "import sys" >nul 2>&1 && set "PYEXE=py -%%V"
  )
)
if not defined PYEXE (
  python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)" >nul 2>&1 && set "PYEXE=python"
)
if not defined PYEXE (
  for %%V in (314 313 312) do (
    if not defined PYEXE (
      if exist "%LocalAppData%\Programs\Python\Python%%V\python.exe" (
        "%LocalAppData%\Programs\Python\Python%%V\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)" >nul 2>&1 && set "PYEXE=%LocalAppData%\Programs\Python\Python%%V\python.exe"
      )
    )
  )
)
goto :eof

:refresh_path
for /f "tokens=2*" %%A in ('reg query "HKCU\Environment" /v PATH 2^>nul') do set "USERPATH=%%B"
for /f "tokens=2*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v PATH 2^>nul') do set "SYSPATH=%%B"
if defined USERPATH set "PATH=!USERPATH!;!PATH!"
if defined SYSPATH set "PATH=!SYSPATH!;!PATH!"
set "PATH=%LocalAppData%\Programs\Python\Python312;%LocalAppData%\Programs\Python\Python312\Scripts;%LocalAppData%\Programs\Python\Launcher;%APPDATA%\npm;%PATH%"
goto :eof

:check_health
REM Health polling uses curl.exe (built into Windows 10+).
REM PowerShell is only a one-time fallback if curl.exe is missing.
set "HEALTH=none"
where curl.exe >nul 2>&1
if !errorlevel!==0 (
  for /f %%C in ('curl.exe -s -o NUL -w "%%{http_code}" --max-time 2 "%HEALTH_URL%" 2^>nul') do set "HEALTH=%%C"
) else (
  for /f %%C in ('powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 '%HEALTH_URL%').StatusCode } catch { if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 0 } }" 2^>nul') do set "HEALTH=%%C"
)
if "!HEALTH!"=="200" goto :eof
if not "!HEALTH!"=="000" if not "!HEALTH!"=="0" if not "!HEALTH!"=="none" set "HEALTH=other"
goto :eof
