@echo off
setlocal EnableDelayedExpansion
title OpenExplee - One Click Setup
cd /d "%~dp0"

echo ============================================================
echo   OpenExplee - One Click Setup
echo   Pehle check hoga: jo cheez pehle se installed hai,
echo   usay SKIP kar diya jayega - usay chheda nahi jayega.
echo ============================================================
echo.

set "APP_URL=http://localhost:8000"
set "HEALTH_URL=http://localhost:8000/api/system/health"
set "SUMMARY="

REM ================= 0) App already running? =================
call :check_health
if "!HEALTH!"=="200" (
  echo OpenExplee pehle se chal raha hai.
  echo Browser mein khol raha hoon: %APP_URL%
  start "" "%APP_URL%"
  echo.
  echo Done. Ye window band kar sakte hain.
  pause
  exit /b 0
)
if "!HEALTH!"=="other" (
  echo [ERROR] Port 8000 kisi aur program ke paas hai,
  echo         aur wo OpenExplee nahi hai. Wo program band
  echo         karke ye file dobara chalain.
  pause
  exit /b 1
)

REM ================= 1) Python (3.12 ya us se UPPER koi bhi) =================
echo [1/6] Python check kar raha hoon...
call :find_python
if defined PYEXE (
  for /f "delims=" %%V in ('!PYEXE! --version 2^>^&1') do set "PYVER=%%V"
  echo   Already installed - SKIP: !PYVER!  (!PYEXE!)
  set "SUMMARY=!SUMMARY!  Python (!PYVER!) ... already installed, skipped\n"
  goto :python_done
)
echo   Python 3.12+ nahi mila - install kar raha hoon...
where winget >nul 2>&1
if !errorlevel!==0 (
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements
  call :refresh_path
  call :find_python
)
if not defined PYEXE (
  set "PY_INSTALLER=%TEMP%\python-3.12.10-amd64.exe"
  echo   python.org se download kar raha hoon...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%PY_INSTALLER%'"
  if exist "!PY_INSTALLER!" (
    echo   Install kar raha hoon (PATH mein khud add hoga)...
    "!PY_INSTALLER!" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_pip=1 Include_test=0
    call :refresh_path
    call :find_python
  )
)
if not defined PYEXE (
  echo [ERROR] Python install nahi ho saka.
  echo Internet check karke dobara chalain, ya khud install karein:
  echo https://www.python.org  (install mein "Add Python to PATH" tick karein)
  pause
  exit /b 1
)
for /f "delims=" %%V in ('!PYEXE! --version 2^>^&1') do set "PYVER=%%V"
echo   Installed: !PYVER!
set "SUMMARY=!SUMMARY!  Python (!PYVER!) ... installed\n"
:python_done
echo.

REM ================= 2) Node.js LTS (npm CLIs ke liye) =================
echo [2/6] Node.js check kar raha hoon...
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
echo   Node.js nahi mila - install kar raha hoon...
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
  echo   [WARN] Node.js install nahi ho saka - CLI tools skip honge,
  echo          lekin app chalega. Baad mein https://nodejs.org se laga lein.
  set "SUMMARY=!SUMMARY!  Node.js ... FAILED (CLI tools skipped)\n"
)
:node_done
echo.

REM ================= 3) Git =================
echo [3/6] Git check kar raha hoon...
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
    echo   [WARN] Git install nahi ho saka (optional hai, app chalega).
    set "SUMMARY=!SUMMARY!  Git ... FAILED (optional)\n"
  )
)
echo.

REM ================= 4) CLI tools (jo hai wo SKIP) =================
echo [4/6] AI CLI tools check kar raha hoon (jo installed hai wo skip)...
where npm >nul 2>&1
if !errorlevel! neq 0 (
  echo   npm nahi mila - saare npm CLI tools skip.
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
    echo   [WARN] Goose install nahi ho saka (optional).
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
    echo   [WARN] Antigravity auto-install nahi ho saka.
    echo          Manual: https://antigravity.google  (app install karein, CLI sath ata hai)
    set "SUMMARY=!SUMMARY!  Antigravity ... MANUAL (antigravity.google)\n"
  )
)

REM Kiro CLI - winget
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
    echo   [WARN] Kiro CLI auto-install nahi ho saka. Manual: https://kiro.dev
    set "SUMMARY=!SUMMARY!  Kiro CLI ... MANUAL (kiro.dev)\n"
  )
)
:cli_done
echo.

REM ================= 5) App environment + requirements =================
echo [5/6] App setup kar raha hoon...
if exist ".venv\Scripts\python.exe" (
  .venv\Scripts\python.exe -c "import sys" >nul 2>&1
  if !errorlevel!==0 (
    echo   Environment already exists - SKIP (usay chheda nahi jayega)
  ) else (
    echo   Purana environment kharab hai - naya bana raha hoon...
    rmdir /s /q .venv
    !PYEXE! -m venv .venv
  )
) else (
  echo   Environment bana raha hoon (!PYEXE! se)...
  !PYEXE! -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] Environment nahi ban saka.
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
  echo   Requirements install kar raha hoon (pehli dafa waqt lagega)...
  "!VPY!" -m pip install --upgrade pip
  "!VPY!" -m pip install -r requirements.txt
  if !errorlevel! neq 0 (
    echo [ERROR] Requirements install fail. Internet check karke dobara chalain.
    pause
    exit /b 1
  )
  copy /y "requirements.txt" "!STAMP!" >nul
)

REM Aider - app ke environment mein (agar pehle se hai to SKIP)
"!VPY!" -m pip show aider-chat >nul 2>&1
if !errorlevel!==0 (
  echo   Already installed - SKIP: Aider
  set "SUMMARY=!SUMMARY!  Aider ... already installed, skipped\n"
) else (
  "!VPY!" -m pip install aider-chat >nul 2>&1
  if !errorlevel!==0 (
    echo   Installed: Aider
    set "SUMMARY=!SUMMARY!  Aider ... installed\n"
  ) else (
    echo   [WARN] Aider install nahi ho saka (optional).
    set "SUMMARY=!SUMMARY!  Aider ... FAILED (optional)\n"
  )
)

if not exist ".env" (
  if exist ".env.example" copy /y ".env.example" ".env" >nul
  echo   Config file bana di hai.
) else (
  echo   Config already exists - SKIP
)
echo.

REM ================= 6) Start app =================
echo [6/6] OpenExplee start kar raha hoon...
start "OpenExplee Server" /min "!VPY!" run.py
set /a TRIES=0
:wait_loop
timeout /t 2 /nobreak >nul
call :check_health
if "!HEALTH!"=="200" goto :up
set /a TRIES+=1
if !TRIES! geq 30 (
  echo [ERROR] App start nahi hua. Is folder mein ye chala kar error dekhein:
  echo   .venv\Scripts\python.exe run.py
  pause
  exit /b 1
)
goto :wait_loop

:up
echo.
echo ============================================================
echo   SUMMARY - kya hua:
echo !SUMMARY!
echo ============================================================
echo.
echo ============================================================
echo   OpenExplee CHAL RAHA HAI
echo   Browser mein ye link khulega:
echo.
echo        %APP_URL%
echo.
echo   Agla step: Connect Accounts mein ja kar Antigravity /
echo   Codex / Kilo / OpenCode par Connect dabain - browser
echo   mein login khul jayega, login karte hi account connect.
echo ============================================================
start "" "%APP_URL%"
echo.
echo Server apni chhoti window mein chal raha hai - usay khula
echo rakhein jab tak OpenExplee use karna hai. Ye window band
echo kar sakte hain.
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
  echo   [WARN] %~1 install nahi ho saka. Manual: npm install -g %~3
  set "SUMMARY=!SUMMARY!  %~1 ... FAILED (manual: npm i -g %~3)\n"
)
goto :eof

:find_python
REM Koi bhi Python 3.12 ya UPPER - sab se upper version pehle try hoga.
REM Jo installed hai wahi use hoga, downgrade kabhi nahi hoga.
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
set "HEALTH=none"
for /f %%C in ('powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 '%HEALTH_URL%').StatusCode } catch { if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 0 } }" 2^>nul') do set "HEALTH=%%C"
if "!HEALTH!"=="200" goto :eof
if not "!HEALTH!"=="0" if not "!HEALTH!"=="none" set "HEALTH=other"
goto :eof
