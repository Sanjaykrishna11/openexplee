# OpenExplee — Documentation

OpenExplee is a free, open-source, Explee-inspired agentic GTM (go-to-market)
platform. You describe your product, set a goal, and a small team of AI agents
researches companies, scores leads, drafts outreach and handles replies — from
your own machine, with your own keys, and with a human approving everything
that gets sent. Python 3.12 + FastAPI + SQLite, with a vanilla-JS single-page
frontend. No build step, no separate database server.

## Start here

| Page | What it is for |
|---|---|
| [Setup](setup.md) | Run it on your own PC, or deploy it on a VPS (Docker or systemd). Every environment variable explained. |
| [User guide](user-guide.md) | Plain-language walkthrough: account, project, email, AI accounts, research, approvals, inbox, Doctor, tasks. |
| [Architecture](architecture.md) | How the parts fit together: components, data flow, task queue, scheduler, provider abstraction. |
| [Modules](modules.md) | Module-by-module reference for the whole backend, including every AI provider, every Doctor check and fix. |
| [Database](database.md) | Every table, what it stores, and how tables relate. |
| [API reference](api.md) | Every HTTP endpoint, grouped by module, with request/response shapes. |
| [Developer guide](developer-guide.md) | Project structure, how to add a provider / agent / tool, how to run the tests, code conventions. |
| [Troubleshooting](troubleshooting.md) | Common errors, what the Doctor checks mean, provider and email problems. |
| [Deployment](deployment.md) | The short deployment notes (the full walkthrough now lives in [Setup](setup.md)). |

## The five-minute version

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py        # http://localhost:8000
```

Register the first account, create a project (research runs automatically),
connect a mailbox under **Email** and an AI account under **Connect Accounts**, review
the business profile and segment draft the research produced, approve outreach
before anything sends. With zero keys configured the app still runs on the
built-in mock provider and says so honestly.

## Honest limits (also in the README)

- No proprietary leads database — leads come from your own search providers
  and crawling.
- Email sending is always approval-gated; agents never send on their own.
- Live behaviour with real LLM/search/mail accounts depends on the accounts
  you connect; see `BUILD-REPORT.md` in the repo root for what was verified
  in the build sandbox versus what needs your environment.
