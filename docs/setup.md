# OpenExplee — Setup

Two ways to run the exact same app: on your own PC (best for subscription
AI CLIs and Ollama — the "Local Engine"), or on a VPS (best for 24/7
background work). Python 3.12 is the only hard requirement locally.

## 1. Run on your own PC

**One-click (recommended):** run the setup script at the repo root —
Windows: double-click `setup.bat` (or `setup.ps1` in PowerShell);
Linux/macOS: `bash setup.sh`.

**Default run = the app only, fast** (under ~2 minutes on a fresh PC):
Python check (any 3.12+; installed via winget `--scope user` or the
python.org silent installer if missing) → `.venv` → dependencies
(skipped on re-runs while `requirements.txt` is unchanged) →
`.env.example` → `.env` if missing → the app starts, the script waits
for `http://localhost:8000` to answer and opens it in your browser. No
Node, Git or CLI tools are installed in the default run. If the app is
already running the script only opens the browser. The port is read
from `$OPENEXPLEE_PORT` > `OPENEXPLEE_PORT` in `.env` > 8000. Keep the
script's window open while you use OpenExplee; stop it there
(Ctrl+C / any key).

**Full toolchain (opt-in):** add one flag — `setup.bat --with-clis`,
`setup.ps1 -WithClis`, `bash setup.sh --with-clis` — and the script
also installs, as a separate best-effort phase:

- **Node.js LTS** and **Git** (winget `--scope user`, or the official
  silent installers),
- the **subscription AI CLIs** via npm: Claude Code
  (`@anthropic-ai/claude-code`), Codex (`@openai/codex`), OpenCode
  (`opencode-ai`), Gemini CLI (`@google/gemini-cli`), Kilo Code
  (`@kilocode/cli`), Qwen Code (`@qwen-code/qwen-code`), Muse
  (`@github/copilot`) and Continue (`@continuedev/cli`); Goose via its
  official `download_cli.ps1`; Antigravity via its official install
  script (binary `agy`); Kiro CLI is a manual install
  (https://kiro.dev) — the script prints the note.

Every toolchain step is check-first and idempotent (already-installed
tools are skipped): one failure never blocks the rest, and the final
summary lists each tool as Installed ✓ / Failed ✗ with a fix hint. Any
single tool can also be installed later from inside the app, on the
**Connect Accounts** page.

**Aider is isolated and opt-in.** Aider is **never** installed into the
app `.venv` (its dependencies could break the app). It installs only
when you ask: `setup.bat --with-aider`, `setup.ps1 -WithAider` or
`bash setup.sh --with-aider` — into its own `.venv-aider` environment
(`python -m venv .venv-aider` + `pip install aider-chat` there) — or
via the **Install** button on Aider's card in Connect Accounts, which
uses the same isolated `.venv-aider`.

**Next step after setup:** open **Connect Accounts** in the app and click
**Connect** on Antigravity / Codex / Kilo Code / OpenCode — a browser
window opens for each tool's own login; the card flips to Connected when
you finish. Installing a CLI never signs you in — the login is always
yours, in your browser, and never leaves your PC.

Manual equivalent:

```bash
git clone <your-fork-url> openexplee
cd openexplee
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # optional — defaults work with zero keys
.venv/bin/python run.py
```

Open http://localhost:8000 and **register the first account** (the first
registration is open; after that, new accounts are created while signed
in).

Or let the installer pick Docker-or-venv for you:

```bash
bash deploy/install.sh
```

Optional extra: the keyless DuckDuckGo search lane uses the `ddgs`
package — `pip install ddgs` enables it (it is commented out in
`requirements.txt` on purpose).

## 2. VPS with Docker

```bash
cp .env.example .env        # set a strong OPENEXPLEE_SECRET_KEY (see §4)
docker compose -f deploy/docker-compose.yml up -d --build
```

- App: http://localhost:8000 (put a reverse proxy with TLS in front —
  see §3).
- Data persists in `./data` on the host (mounted to `/app/data`).
- Logs: `docker compose -f deploy/docker-compose.yml logs -f`
- Stop: `docker compose -f deploy/docker-compose.yml down`
- The image is `python:3.12-slim` + `requirements.txt`; the container runs
  `python run.py` with `OPENEXPLEE_DATA_DIR=/app/data`,
  `OPENEXPLEE_HOST=0.0.0.0`, `OPENEXPLEE_PORT=8000`.

## 3. VPS with systemd (no Docker)

```bash
# on the server, as root or with sudo
apt update && apt install -y python3.12 python3.12-venv git
useradd --system --home /opt/openexplee openexplee || true
git clone <your-fork-url> /opt/openexplee
cd /opt/openexplee
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# edit .env: set a strong OPENEXPLEE_SECRET_KEY, e.g. output of:
#   openssl rand -hex 32
mkdir -p data && chown -R openexplee:openexplee /opt/openexplee
cp deploy/openexplee.service /etc/systemd/system/
# in the unit, uncomment User=/Group= openexplee
systemctl daemon-reload
systemctl enable --now openexplee
systemctl status openexplee
```

The shipped unit runs
`uvicorn app.main:app --host 0.0.0.0 --port 8000` with
`EnvironmentFile=/opt/openexplee/.env` and `Restart=on-failure`.
Note: under systemd the PATH is minimal — subscription CLIs must be
installed system-wide or with their full path visible to the service
user, or the Doctor's `providers` check will (correctly) report them
missing.

Put a reverse proxy (Caddy or nginx) with TLS in front before exposing
it publicly. Example Caddyfile line:

```
app.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

## 4. Every environment variable

Copy `.env.example` to `.env` — the file in the repo is fully commented
and matches this table. **All variables are optional.** The app loads
`.env` itself at startup (via `python-dotenv`), so values in `.env`
take effect without exporting them in your shell; real environment
variables still win over `.env` values.

| Variable | Default | What it does |
|---|---|---|
| `OPENEXPLEE_DATA_DIR` | `./data` | All persistent state: SQLite DB, `.secret_key` file, email attachments, Doctor subfolders (`attachments/`, `cache/`, `logs/`, `backups/`). Back up this whole directory |
| `OPENEXPLEE_SECRET_KEY` | auto-generated into the data dir (0600) | Session signing + derives the Fernet key encrypting stored API keys and mailbox passwords. **Changing it after secrets are stored makes them undecryptable** — re-enter them in the app |
| `OPENEXPLEE_HOST` | `127.0.0.1` | Bind address for `python run.py`. Docker/systemd use `0.0.0.0` inside their unit |
| `OPENEXPLEE_PORT` | `8000` | Bind port |
| `OPENEXPLEE_PROVIDER` | *(unset = automatic)* | Force one provider: `mock`, `cli`, `ollama`, `anthropic`, `openai`, `openrouter`, `deepseek`, `groq`, `cerebras`, `github`, `huggingface`, `nvidia`, `cloudflare`, `mistral`, `sambanova`, `cohere`, `llamacpp` |
| `OPENAI_API_KEY` | *(unset)* | Optional: read directly from the environment by the provider registry (same effect as saving the OpenAI key in Connect Accounts) |
| `ANTHROPIC_API_KEY` | *(unset)* | Optional: same, for Anthropic |
| `OPENEXPLEE_SEARCH_MOCK` | *(unset)* | `1` = deterministic mock search results (tests/demos only) |
| `SEARXNG_URL` | *(unset)* | Base URL of your self-hosted SearXNG instance — enables that keyless search lane |
| `TAVILY_API_KEY` | *(unset)* | Tavily search lane key (or save it in Connect Accounts). Soft cap 1000/month |
| `LINKUP_API_KEY` | *(unset)* | Linkup search lane key. Soft cap 4000/month |
| `EXA_API_KEY` | *(unset)* | Exa search lane key. Soft cap 2500/month |
| `LANGSEARCH_API_KEY` | *(unset)* | LangSearch lane key. Soft cap 100000/month |
| `SERPER_API_KEY` | *(unset)* | Serper lane key. Soft cap 2500/month |
| `OPENEXPLEE_ALLOW_LOCAL_CRAWL` | *(unset)* | `1` = let the crawler fetch localhost/private IPs. **Dev/tests only — it weakens the SSRF guard.** Link-local/cloud-metadata stays blocked regardless |
| `GOSOM_API_URL` | `http://localhost:8080/api/v1/jobs` | URL of a locally running gosom (Google Maps scraper) API for the optional Maps adapter |

Search-provider keys and LLM keys can equally be saved in the app under
**Connect Accounts** — they are stored Fernet-encrypted in the DB and only
ever displayed masked. Environment and UI are alternatives, not both
required.

## 5. Updating

```bash
cd /opt/openexplee            # or your clone dir
bash deploy/backup.sh         # always back up first
git pull
.venv/bin/pip install -r requirements.txt
systemctl restart openexplee  # or: docker compose -f deploy/docker-compose.yml up -d --build
```

The DB schema is created/migrated idempotently at startup (`init_db()`),
so there is no manual migration step.

## 6. Backup & restore

```bash
bash deploy/backup.sh
# -> backups/openexplee-backup-YYYYMMDD-HHMMSS.tar.gz (whole data dir)

# restore (stop the app first!):
bash deploy/restore.sh backups/openexplee-backup-YYYYMMDD-HHMMSS.tar.gz
```

Restore asks for confirmation, copies the current data dir to
`backups/pre-restore-<timestamp>/` as a safety net, then replaces it.
Never back up by copying the live `.db` file alone — WAL mode keeps
recent writes in the `-wal` sidecar file; archive the whole data dir
(the script does).

## 7. First-run checklist

1. Register the first account.
2. **Connect Accounts:** connect an AI account (a logged-in local CLI, an
   Ollama install, or a free API key) — otherwise the mock provider
   answers and the UI labels it as a fallback.
3. **Inbox → Accounts:** connect your mailbox (app password) and run
   **Test Connection**.
4. Create a **Project** with your website and business details — research
   runs automatically.
5. Open the **Doctor** page once: everything green (or honestly explained)
   means the install is healthy. See [user-guide.md](user-guide.md).
