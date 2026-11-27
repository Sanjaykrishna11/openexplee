# OpenExplee - one-click setup & start (Windows, PowerShell)
#
#   Right-click -> Run with PowerShell, or from a terminal:
#       powershell -ExecutionPolicy Bypass -File setup.ps1
#
# Default (fast) flow - the app comes first:
#   1. Finds Python 3.12+; if missing, installs it (winget
#      Python.Python.3.12 --scope user, or the python.org silent
#      installer with PrependPath=1).
#   2. Creates .venv (once) and installs requirements.txt into it
#      (skipped on later runs while requirements.txt is unchanged).
#   3. Copies .env.example -> .env if .env is missing.
#   4. Starts the app, waits until http://localhost:8000 answers,
#      then opens your default browser there and prints the link.
#   5. If OpenExplee is already running, it just opens the browser.
#
# Optional extras (only with these switches):
#   -WithClis   Also install the AI toolchain (best effort - failures
#               never stop setup): Node.js LTS, Git, the npm CLI tools
#               (Claude Code, Codex, OpenCode, Gemini CLI, Kilo Code,
#               Qwen Code, Muse CLI, Continue CLI), Goose and
#               Antigravity CLI. Kiro CLI is manual (https://kiro.dev);
#               Amazon Q is skipped (replaced by Kiro). A summary
#               table prints at the end.
#   -WithAider  Also install Aider - into an ISOLATED .venv-aider
#               environment, never into the app .venv. (It can also be
#               installed later from the app's Connect Accounts page.)
#
# All winget installs use --scope user, so no admin/UAC prompt.
# Re-running is fast and safe (idempotent). Press Enter here to stop.

param(
    [switch]$WithClis,
    [switch]$WithAider
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

function Fail([string]$Message) {
    Write-Host ""
    Write-Host "ERROR: $Message" -ForegroundColor Red
    Write-Host ""
    Read-Host "Press Enter to close"
    exit 1
}

function Get-HealthCode([string]$Url) {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri $Url
        return [int]$resp.StatusCode
    } catch {
        if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
        return 0
    }
}

function Test-PortOpen([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne(500)) { return $false }
        $client.EndConnect($iar)
        return $true
    } catch { return $false } finally { $client.Close() }
}

# ------------------------------------------------------- toolchain helpers
# Every toolchain step is best effort: results are collected here and
# printed as a summary table at the end; a failure never aborts setup.
$script:TcLines = New-Object System.Collections.Generic.List[string]

function Add-Tc([string]$Status, [string]$Name, [string]$Hint = '') {
    $script:TcLines.Add("[$Status] $Name")
    if ($Hint) { $script:TcLines.Add("       Fix: $Hint") }
}

function Test-Cmd([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Refresh-PathEx {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user    = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user;$env:Path"
    foreach ($p in @("$env:ProgramFiles\nodejs", "$env:APPDATA\npm", "$env:USERPROFILE\.local\bin")) {
        if ($p -and ($env:Path -notlike "*$p*")) { $env:Path = "$p;$env:Path" }
    }
}

function Install-NpmCli([string]$Cmd, [string]$Pkg, [string]$Name) {
    if (Test-Cmd $Cmd) { Add-Tc 'OK' "$Name (already installed)"; return }
    if (-not (Test-Cmd 'npm')) {
        Add-Tc 'FAILED' $Name 'npm is missing - install Node.js LTS from https://nodejs.org then re-run setup.ps1'
        return
    }
    Write-Host "==> Installing $Name..."
    try { & npm install -g $Pkg 2>$null | Out-Null } catch {}
    Refresh-PathEx
    if (Test-Cmd $Cmd) { Add-Tc 'OK' $Name }
    else { Add-Tc 'FAILED' $Name "Re-run in a terminal: npm install -g $Pkg" }
}

function Show-TcSummary {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  Toolchain summary - Installed OK / Failed"
    Write-Host "============================================================"
    foreach ($line in $script:TcLines) { Write-Host $line }
    Write-Host "============================================================"
}

function Show-NextSteps {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  NEXT STEPS"
    Write-Host "============================================================"
    Write-Host "  NEXT: In OpenExplee open Connect Accounts -> click Connect on"
    Write-Host "  Antigravity, Codex, Kilo Code and OpenCode -> sign in in the"
    Write-Host "  browser window that opens. Free models are selected"
    Write-Host "  automatically."
    Write-Host "============================================================"
}

Write-Host "============================================================"
Write-Host "  OpenExplee - one-click setup"
Write-Host "  Folder: $PSScriptRoot"
Write-Host "============================================================"

# ---------------------------------------------------------------- .env (once)
if (-not (Test-Path '.env') -and (Test-Path '.env.example')) {
    Copy-Item '.env.example' '.env'
    Write-Host "==> Created .env from .env.example (defaults work with zero keys)."
}

# ---------------------------------------------------------------- port
# Priority: $env:OPENEXPLEE_PORT > OPENEXPLEE_PORT in .env > 8000.
$Port = 8000
if ($env:OPENEXPLEE_PORT) {
    $Port = [int]$env:OPENEXPLEE_PORT
} elseif (Test-Path '.env') {
    foreach ($line in Get-Content '.env') {
        if ($line -match '^\s*OPENEXPLEE_PORT\s*=\s*(\d+)\s*$') { $Port = [int]$Matches[1] }
    }
}
$env:OPENEXPLEE_PORT = "$Port"
$Url    = "http://localhost:$Port"
$Health = "http://127.0.0.1:$Port/api/system/health"

function Show-Link {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  OpenExplee is running - open this link in your browser:"
    Write-Host ""
    Write-Host "      $Url"
    Write-Host ""
    Write-Host "  First time? Register the first account on that page."
    Write-Host "============================================================"
}

# ------------------------------------------- already running? (fast path)
if ((Get-HealthCode $Health) -eq 200) {
    Write-Host "==> OpenExplee is already running on port $Port - opening your browser."
    Show-Link
    Start-Process $Url
    exit 0
}

# ---------------------------------------------------------------- python
$PyExe  = $null
$PyArgs = @()
$candidates = @(
    @{ Exe = 'py';      Args = @('-3.12') },
    @{ Exe = 'py';      Args = @('-3.13') },
    @{ Exe = 'py';      Args = @('-3.14') },
    @{ Exe = 'py';      Args = @('-3') },
    @{ Exe = 'python';  Args = @() },
    @{ Exe = 'python3'; Args = @() }
)
foreach ($cand in $candidates) {
    if (-not (Get-Command $cand.Exe -ErrorAction SilentlyContinue)) { continue }
    & $cand.Exe @($cand.Args) -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $PyExe = $cand.Exe; $PyArgs = $cand.Args; break }
}
if (-not $PyExe) {
    # Python is missing - install it: winget (user scope, no UAC)
    # first, then the official python.org silent installer.
    Write-Host "==> Python 3.12+ was not found - installing it now..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        try { & winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements 2>$null | Out-Null } catch {}
        Refresh-PathEx
    }
    if (-not (Get-Command python -ErrorAction SilentlyContinue) -and
        -not (Get-Command py -ErrorAction SilentlyContinue)) {
        $PyInstaller = Join-Path $env:TEMP 'python-3.12.10-amd64.exe'
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $PyInstaller -ErrorAction Stop
            Start-Process $PyInstaller -ArgumentList @('/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'Include_pip=1', 'Include_test=0') -Wait
        } catch {}
        Refresh-PathEx
    }
    foreach ($cand in $candidates) {
        if (-not (Get-Command $cand.Exe -ErrorAction SilentlyContinue)) { continue }
        & $cand.Exe @($cand.Args) -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $PyExe = $cand.Exe; $PyArgs = $cand.Args; break }
    }
}
if (-not $PyExe) {
    Fail "Python could not be installed automatically.`n`n  1. Download Python from https://www.python.org/downloads/`n  2. Run the installer and TICK the box 'Add Python to PATH'.`n  3. Run setup.ps1 again."
}
$PyVersion = (& $PyExe @PyArgs --version 2>&1) -join ' '
Write-Host "==> Using $PyVersion ($PyExe $($PyArgs -join ' '))"

# ------------------------------------------- toolchain (OPT-IN: -WithClis)
# Skipped entirely in the default fast flow - the app does not need
# any of it to run. With -WithClis it runs here, clearly separated
# from the app setup; every step is best effort: nothing in this
# section may abort setup, ErrorActionPreference is relaxed for the
# whole phase and every result lands in the summary.
if (-not $WithClis) {
    Write-Host "==> Skipping the AI CLI toolchain (the app does not need it)."
    Write-Host "    To install Node.js, Git and the AI CLIs too, run:  .\setup.ps1 -WithClis"
    Add-Tc 'SKIPPED' 'AI CLI toolchain' 'Run .\setup.ps1 -WithClis to install it'
} else {
Write-Host "==> Toolchain: Node.js, Git and AI CLI tools (best effort)..."
$PrevEAP = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    # Node.js LTS: winget first, then the official MSI.
    if (Test-Cmd 'node') {
        Add-Tc 'OK' 'Node.js LTS (already installed)'
    } else {
        if (Test-Cmd 'winget') {
            try { & winget install -e --id OpenJS.NodeJS.LTS --scope user --silent --accept-source-agreements --accept-package-agreements 2>$null | Out-Null } catch {}
            Refresh-PathEx
        }
        if (-not (Test-Cmd 'node')) {
            $NodeMsi = Join-Path $env:TEMP 'node-v22.14.0-x64.msi'
            try {
                Invoke-WebRequest -Uri 'https://nodejs.org/dist/v22.14.0/node-v22.14.0-x64.msi' -OutFile $NodeMsi -ErrorAction Stop
                Start-Process msiexec -ArgumentList @('/i', $NodeMsi, '/quiet', '/norestart') -Wait
            } catch {}
            Refresh-PathEx
        }
        if (Test-Cmd 'node') { Add-Tc 'OK' 'Node.js LTS' }
        else { Add-Tc 'FAILED' 'Node.js LTS' 'Install Node.js LTS manually from https://nodejs.org then re-run setup.ps1' }
    }

    # Git (warning only on failure)
    if (Test-Cmd 'git') {
        Add-Tc 'OK' 'Git (already installed)'
    } else {
        if (Test-Cmd 'winget') {
            try { & winget install -e --id Git.Git --scope user --silent --accept-source-agreements --accept-package-agreements 2>$null | Out-Null } catch {}
            Refresh-PathEx
        }
        if (Test-Cmd 'git') { Add-Tc 'OK' 'Git' }
        else { Add-Tc 'FAILED' 'Git' 'Install Git manually from https://git-scm.com/downloads then re-run setup.ps1' }
    }

    # CLI tools via npm (skipped fast when the command already exists)
    Install-NpmCli 'claude'   '@anthropic-ai/claude-code' 'Claude Code'
    Install-NpmCli 'codex'    '@openai/codex'             'Codex'
    Install-NpmCli 'opencode' 'opencode-ai'               'OpenCode'
    Install-NpmCli 'gemini'   '@google/gemini-cli'        'Gemini CLI'
    Install-NpmCli 'kilo'     '@kilocode/cli'             'Kilo Code'
    Install-NpmCli 'qwen'     '@qwen-code/qwen-code'      'Qwen Code'
    Install-NpmCli 'copilot'  '@github/copilot'           'Muse CLI'
    Install-NpmCli 'cn'       '@continuedev/cli'          'Continue CLI'

    # Kiro CLI - not on npm: try winget, else manual.
    if (Test-Cmd 'kiro-cli') {
        Add-Tc 'OK' 'Kiro CLI (already installed)'
    } else {
        $KiroOk = $false
        if (Test-Cmd 'winget') {
            try { & winget install -e --id Amazon.KiroCLI --scope user --silent --accept-source-agreements --accept-package-agreements 2>$null | Out-Null } catch {}
            Refresh-PathEx
            $KiroOk = Test-Cmd 'kiro-cli'
        }
        if ($KiroOk) { Add-Tc 'OK' 'Kiro CLI' }
        else { Add-Tc 'MANUAL' 'Kiro CLI' 'Kiro CLI: install from https://kiro.dev' }
    }

    # Amazon Q - legacy/deprecated, replaced by Kiro. Never installed.
    Add-Tc 'SKIPPED' 'Amazon Q - replaced by Kiro - skipped'

    # Goose - official Windows route: download_cli.ps1.
    if (Test-Cmd 'goose') {
        Add-Tc 'OK' 'Goose (already installed)'
    } else {
        Write-Host "==> Installing Goose..."
        $GoosePs = Join-Path $env:TEMP 'goose_download_cli.ps1'
        try {
            Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/aaif-goose/goose/main/download_cli.ps1' -OutFile $GoosePs -ErrorAction Stop
            & powershell -NoProfile -ExecutionPolicy Bypass -File $GoosePs
        } catch {}
        Refresh-PathEx
        if (Test-Cmd 'goose') { Add-Tc 'OK' 'Goose' }
        else { Add-Tc 'FAILED' 'Goose' 'See https://goose-docs.ai for the manual install' }
    }

    # Antigravity CLI - official PowerShell one-liner, installs `agy`.
    if (Test-Cmd 'agy') {
        Add-Tc 'OK' 'Antigravity CLI (already installed)'
    } else {
        Write-Host "==> Installing Antigravity CLI..."
        try { & powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://antigravity.google/cli/install.ps1 | iex" } catch {}
        Refresh-PathEx
        if (Test-Cmd 'agy') { Add-Tc 'OK' 'Antigravity CLI' }
        else { Add-Tc 'FAILED' 'Antigravity CLI' 'Install manually from https://antigravity.google' }
    }
} catch {
    Write-Host "==> Toolchain phase hit a problem - continuing with app setup anyway."
}
$ErrorActionPreference = $PrevEAP
Write-Host "==> Toolchain phase done - continuing with OpenExplee setup."
}

# Port busy with something that is not OpenExplee?
if (Test-PortOpen $Port) {
    Fail "Port $Port is already in use by another program (it answers, but it is not OpenExplee).`nStop that program, or set a different port first, e.g.:`n    `$env:OPENEXPLEE_PORT = 8001; .\setup.ps1"
}

# ---------------------------------------------------------------- venv
$VPy = '.venv\Scripts\python.exe'
if (-not (Test-Path $VPy)) {
    if (Test-Path '.venv') {
        Write-Host "==> Existing .venv looks incomplete - recreating it."
        Remove-Item -Recurse -Force '.venv'
    }
    Write-Host "==> Creating virtual environment (.venv) - first run only..."
    & $PyExe @PyArgs -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Fail "Could not create the virtual environment (.venv).`nTry installing Python again from https://www.python.org/downloads/ (tick 'Add Python to PATH'), then run setup.ps1 again."
    }
}

# ---------------------------------------------------------------- deps
# Stamp = SHA256 of requirements.txt; skip pip entirely while it matches.
$Stamp = '.venv\.openexplee-requirements.sha256'
$ReqHash = (Get-FileHash 'requirements.txt' -Algorithm SHA256).Hash
$NeedInstall = $true
if ((Test-Path $Stamp) -and ((Get-Content $Stamp -Raw).Trim() -eq $ReqHash)) {
    $NeedInstall = $false
}
if (-not $NeedInstall) {
    Write-Host "==> Dependencies already installed - skipping (fast re-run)."
} else {
    Write-Host "==> Installing dependencies (this can take a minute on first run)..."
    & $VPy -m pip install --upgrade pip 2>$null | Out-Null
    & $VPy -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Fail "Dependency installation failed.`nScroll up for the pip error, check your internet connection, then run setup.ps1 again."
    }
    Set-Content -Path $Stamp -Value $ReqHash -NoNewline
}

# --------------------------------------- aider (OPT-IN: -WithAider)
# Aider is NEVER installed into the app .venv. Opt-in only, into its
# own isolated .venv-aider environment. Without -WithAider it is
# skipped here; it can also be installed later from the app's
# Connect Accounts page (Install button).
if (-not $WithAider) {
    Write-Host "==> Skipping Aider (isolated install: .\setup.ps1 -WithAider, or the in-app Install button)."
    Add-Tc 'SKIPPED' 'Aider' 'Isolated .venv-aider install: .\setup.ps1 -WithAider or the in-app Install button'
} else {
    Write-Host "==> Installing Aider into its isolated .venv-aider environment (best effort)..."
    $PrevEAP = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    if (Test-Path '.venv-aider\Scripts\aider.exe') {
        Add-Tc 'OK' 'Aider (.venv-aider, already installed)'
    } else {
        if (-not (Test-Path '.venv-aider\Scripts\python.exe')) {
            try { & $PyExe @PyArgs -m venv .venv-aider } catch {}
        }
        if (Test-Path '.venv-aider\Scripts\python.exe') {
            try { & '.venv-aider\Scripts\python.exe' -m pip install aider-chat 2>$null | Out-Null } catch {}
        }
        if (Test-Path '.venv-aider\Scripts\aider.exe') { Add-Tc 'OK' 'Aider (.venv-aider)' }
        else { Add-Tc 'FAILED' 'Aider (.venv-aider)' 'Re-run in a terminal: .venv-aider\Scripts\python.exe -m pip install aider-chat' }
    }
    $ErrorActionPreference = $PrevEAP
}

# ---------------------------------------------------------------- start
if (-not (Test-Path 'data')) { New-Item -ItemType Directory 'data' | Out-Null }
$Log = 'data\setup-server.log'
Write-Host "==> Starting OpenExplee (log: $Log)..."
$proc = Start-Process -FilePath $VPy -ArgumentList 'run.py' -NoNewWindow -PassThru `
        -RedirectStandardOutput $Log -RedirectStandardError 'data\setup-server.err.log'

Write-Host -NoNewline "==> Waiting for the server to come up"
$Up = $false
foreach ($i in 1..60) {
    if ($proc.HasExited) {
        Write-Host ""
        Write-Host "---- last lines of $Log ----"
        if (Test-Path $Log) { Get-Content $Log -Tail 20 }
        Fail "The server exited while starting - see the log lines above (full log: $Log)."
    }
    if ((Get-HealthCode $Health) -eq 200) { $Up = $true; break }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 1
}
Write-Host ""
if (-not $Up) {
    if (Test-Path $Log) { Get-Content $Log -Tail 20 }
    Fail "The server did not answer within 60 seconds - see $Log."
}

Show-Link
Start-Process $Url
Show-TcSummary
Show-NextSteps
Write-Host ""
Write-Host "The server is running from this window (PID $($proc.Id))."
Read-Host "Press Enter to stop OpenExplee"
if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
Write-Host "==> OpenExplee stopped."
