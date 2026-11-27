# OpenExplee — Deployment (short version)

> The full, current walkthrough — local run, Docker, systemd VPS,
> updating, backup/restore, and every environment variable — lives in
> **[setup.md](setup.md)**. This page is the quick summary so existing
> links keep working.

## Local run (no Docker)

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # optional — defaults work with zero keys
.venv/bin/python run.py     # http://localhost:8000
```

Or: `bash deploy/install.sh` (picks Docker or venv for you).

## Docker

```bash
cp .env.example .env
docker compose -f deploy/docker-compose.yml up -d --build
```

Data persists in `./data` on the host (mounted to `/app/data`). Logs:
`docker compose -f deploy/docker-compose.yml logs -f`.

## VPS (systemd, no Docker)

Install Python 3.12, clone to `/opt/openexplee`, create the venv, set a
strong `OPENEXPLEE_SECRET_KEY` in `.env` (`openssl rand -hex 32`), copy
`deploy/openexplee.service` to `/etc/systemd/system/`, then
`systemctl enable --now openexplee`. Put Caddy or nginx with TLS in front
of port 8000 before exposing it publicly. Step-by-step commands:
[setup.md §3](setup.md#3-vps-with-systemd-no-docker).

## Updating, backup, restore

Back up first (`bash deploy/backup.sh`), `git pull`, reinstall
requirements, restart the service or rebuild the container. The schema
migrates itself idempotently at startup — no manual migration step.
Restore with `bash deploy/restore.sh <backup.tar.gz>` (app stopped).
Details: [setup.md §5–6](setup.md#5-updating).

## Configuration

All configuration is via `.env` / environment variables — the complete
table is in [setup.md §4](setup.md#4-every-environment-variable) and the
repo's `.env.example` is fully commented to match. API keys for LLM and
search providers can also be added later in the app under
**Models & Keys** (stored Fernet-encrypted, shown masked only).
