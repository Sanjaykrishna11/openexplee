# OpenExplee — User guide

Plain-language guide. No technical knowledge needed. OpenExplee helps you
find customers for your business: you describe what you sell, it researches
your market, drafts outreach emails, and handles replies — **but nothing is
ever sent without your approval**.

## 1. Create your account

Open the app (http://localhost:8000 on your own PC, or your server
address). On a fresh install the sign-in screen shows **Register** — create
the first account with your email and a password (at least 8 characters).
From then on the sign-in screen shows **Login only**: while signed out,
nothing of the app is visible at all, and new accounts can only be created
by someone who is already signed in — this keeps your installation
private.

### Changing your email or password

Go to **Settings → Account**. To change your **email**, type the new email
and your current password (the new email must not belong to another
account). To change your **password**, type your current password and a
new one (at least 8 characters): you stay signed in on this device, and
every other signed-in session is signed out.

## 2. Connect an AI account (so the agents can think)

Without this step the app uses a built-in "mock" brain: every screen works,
but answers are simple demo text. The app always tells you honestly when
the mock is active.

### The Quick Start card

On a new install, the top of the page shows a **Quick Start** card: a
short checklist that walks you through the few steps that make the app
actually useful — connect one AI account, add your mailbox, create your
first project. Each step links straight to the right page and ticks
itself off as you finish it. When everything is done the card goes
away; nothing else on the page changes.

### Finding your way around

The left sidebar keeps the **six core pages** you use every day —
Dashboard, Chat, Projects, Leads, Outreach and Email. Everything else
(Agents, Tasks, Memory, Websites, Tools, Analytics, Connect Accounts,
System Health, Deployment, Settings) lives under **Advanced** — same
pages, just folded away so the daily view stays simple.

Go to **Connect Accounts**. Every provider has its own card — with its real
logo, what it costs, its live status, and two buttons:

- **Setup Instructions** — a page for that provider only: what it is, what
  the setup script already installed for you, the exact steps to connect,
  official links, and troubleshooting.
- **Connect** — what happens depends on the kind of provider:
  - **Subscription CLIs** (Antigravity, Codex, Kilo Code, OpenCode,
    Claude Code, Gemini, Copilot, Qwen, Amazon Q, Goose, Kiro, Aider,
    Continue): the app starts that tool's own login on your computer —
    your browser opens and you sign in with the tool itself. The card
    waits, then flips to **Connected** by itself. Your login never leaves
    your computer and is never shown to the app.
  - **Not installed yet? Use Install & Connect.** If a tool is missing,
    its card shows **Install & Connect** instead: one click installs the
    tool for you, then immediately starts its browser login — install
    and sign-in in a single flow, no terminal and no re-running setup
    scripts. (Aider installs into its own isolated `.venv-aider`
    environment, never into the app's environment.)
  - **Goose, Aider and Continue** are set up by configuration rather
    than a browser login: their Connect opens a small **config dialog**
    where you pick the model/provider details the tool should use;
    saving the config is what connects them.
  - **API-key providers**: a secure box opens for the key. It is stored
    encrypted, only ever shown masked, and the app makes one small real
    test call — the card flips to **Connected** only if the test answers.
  - **Ollama / local**: Connect simply detects and tests your local
    server. Fully offline, fully free.

Each card also shows an honest **cost badge**: *Free*, *Freemium — free
tier available*, or *Paid*, with a one-line reason (for example "Requires
a paid ChatGPT plan" for Codex). The **Free Only** switch at the top hides
every paid provider — "Showing X of Y" tells you how many cards are
visible. When a provider becomes Connected, its **best free model is
selected automatically**; you can change it in the card's model dropdown.

**Refresh status** re-checks every provider (installed? signed in?) using
each tool's real login signal — a card never claims Connected unless the
tool itself proves it.

### The fallback chain

At the bottom of the page is the **fallback chain**: the order the app
tries providers in. By default: Antigravity → Codex → Kilo Code →
OpenCode → the other subscription CLIs → the free API providers → Ollama
→ mock (clearly labelled last resort). Anything not installed or not
connected is skipped automatically. You can reorder the chain with the
up/down arrows; your order is saved.

## 3. Email — your mailboxes

Email has its own top-level section in the sidebar: **Email**, with four
tabs.

### Accounts tab — connect one or more mailboxes

Click **Add account** and fill in the mailbox details (server addresses,
ports, and an **app password** — for Gmail and Microsoft accounts you must
create an app password in the mailbox settings; your normal password will
not work with 2FA on). Adding a second or third mailbox is the same form.

Click **Test connection** before saving: it checks sending (SMTP) and
receiving (IMAP) separately and tells you exactly which one failed and
why. Each account card shows its status — last sync, last test, last
error — and has Test / Sync / Edit / Delete actions and a sync on-off
switch.

### Inbox tab

Your mail, with folders (Inbox, Sent, Drafts, …), threads, attachments
and search. The mailbox switcher at the top views one account or **All
accounts** together, and the project filter narrows to one project's
mail. Drafts written by agents wait here for your approval — nothing an
agent writes is ever sent without it.

### Compose & Sent tab

Write a new email yourself and pick **which account sends it** (your
display name and signature for that account are used). Mail you write
yourself sends immediately; the Sent list below shows what went out per
account. (Agent-written mail still always waits for your approval.)

### Email Settings tab

Every account has its **own** settings — display name, signature, sync
frequency (minutes), sync on/off, default account, project binding —
editing one account never touches another. Below them are the global
AI preferences: AI summaries, AI reply drafts, and reply classification
can each be switched off, and the app then refuses those AI actions
everywhere.

### Global vs per-project email accounts
- A **global** account (no project chosen) is your general mailbox and the
  default sender for everything.
- A **per-project** account is bound to one project (choose the project in
  the account form, or pick the account when creating/editing the project).
  When that project sends outreach, its own mailbox is used automatically.
  If a project has no mailbox of its own, the global default is used —
  you never have to think about it again after setting it up.

## 4. Create a project (tell it about your business)

Go to **Projects → New project** and fill in as much as you can:

- **Name** and **website**
- **Description** — what the business is
- **Services** — what you sell
- **Target audience** — who buys it
- **Tone notes** — how your brand sounds (friendly, formal, …)
- **Details** — anything else the agents should know
- Optionally, the **email account** for this project (see §3)

The more you write, the better the research and the emails. You can edit
all of this later.

## 5. Automatic research — review the profile, approve the segment

As soon as a project has a website or a description, research starts by
itself in the background (watch it under **Tasks**). It reads your
website, searches the web, and writes a **business profile**: a summary,
your services and products, your ideal customer, selling points,
competitors, a suggested goal, and a **draft audience segment** (who to
contact first).

Your two jobs:

1. **Read the profile** on the project page. Wrong or thin? Add more
   business details (step 4) and press **Re-run research**.
2. **Approve the segment draft.** Open **Segments**, check the draft
   (pain, keywords, who to include/exclude, geography), edit anything,
   then **Approve**. Nothing is contacted based on an unapproved draft.

Then set the project's **Goal** (what success means: a call, a meeting, a
signup…) on the project page.

### Smart Q&A and the onboarding wizard (v3)

A new project opens a short **onboarding wizard** — three questions, one
at a time ("Question 1 of 3"), each pre-filled from what research learned
about your business:

1. **Who should we target first?** — pick a suggestion or type your own.
2. **What is your main goal?** — a call, signups, replies, a meeting, or
   sending people to a link (you can paste the link right there).
3. **Which channels should the hunt use?** — the hunt engines (below)
   that fit your business are pre-selected, each with a plain-language
   reason; toggle any of them on or off.

Not ready? **Skip for now** — nothing is lost, and the same three
questions stay available on the project page as the **Smart Q&A** card,
where you can answer or change them any time. Your answers are saved on
the project and shape the goal, the segment draft and the next hunt.

## 6. Find leads and prepare outreach

- On an approved segment, run a **search**: the app finds matching
  companies, enriches them, removes duplicates and scores each lead
  0–100 **with a written reason**. Browse them under **Leads** (you can
  export a CSV).
- **Keyless hunt (v3):** a segment's **Find Leads Automatically** panel
  runs several free, no-API-key sources **in parallel** — job boards
  (companies actively hiring), local maps & directories, domain OSINT
  (published emails), web search, LinkedIn X-Ray (public pages only, no
  login) and public communities (GitHub / Reddit / YouTube). The panel
  shows live per-source progress and an honest per-source result
  (done / empty / unavailable / error). Duplicates across sources are
  merged, emails are found or role addresses (`contact@`, `hello@`,
  `info@`, `support@`) are looked up when no person is named, and SMTP
  verification is capped at 5 seconds per address. If a hunt finds
  nothing, it says so plainly, names the sources that ran, and suggests
  adding a free search API key under **Connect AI** (Tavily/Exa free
  tiers) for more coverage — it never invents leads.
- Under **Outreach**, generate or write an email **sequence** (first email
  + follow-ups), then **build the outbox**. Every email lands in the
  outbox as *pending approval*.

## 7. Approve outreach before it sends — always

Open the **Outbox**, read each email, and **Approve** or **Reject** it.
Approved emails are sent by the background heartbeat (replies first, then
approved sends, then new drafts) from the project's mailbox. The same
rule applies inside the Inbox: when the AI drafts a reply, it waits in
**Drafts** as *pending approval* until you approve it. **Agents can
draft; only you can send.**

## 8. Read your inbox, filtered by project

The **Inbox** works like a normal mail app: folders on the left, message
list, reading pane, search, star, move. Useful extras:

- **Project filter:** pick a project to see only the mail of the accounts
  bound to that project — handy when different businesses use different
  mailboxes.
- **AI actions** on any message: **Summarize** (thread summary),
  **Draft reply** (goes to Drafts for your approval), **Extract actions**
  (names, deadlines, requests), and reply **classification**
  (interested / objection / question / spam…) so hot replies stand out.

## 9. The Doctor page — when something feels wrong

Open **Doctor**. It runs a list of health checks (database, storage,
encryption, background worker, email accounts, AI providers, search,
backups, and more) and shows each as OK, warning or error, in plain
language, with a hint.

- If a check offers a **Fix** button, the fix is safe by design: fixes
  never touch your passwords or API keys and never delete your data
  (emails, leads, memories are untouchable). Examples: create missing
  folders, repair the search index, restart the background worker,
  re-test an email account.
- **Fix all** applies every available safe fix at once.
- The Doctor also runs its safe fixes automatically once at startup
  (you can switch that off on the same page).
- **Download summary** gives you a plain-text health report with all
  secrets removed — safe to share when asking for help.

## 10. Tasks and logs — see what the agents did

**Tasks** lists every background job (research, inbox handling, outreach
drafting, prospecting…): what it was, who ran it, its status, and — when
you open one — its step-by-step logs and its result or error. If something
failed, the error text is shown honestly; retryable jobs can be re-queued
from the Doctor page. **Agents** shows the six agent team members (scout,
writer, sender, handler, analyst, gtm) and lets you adjust their
instructions and tools.

## 11. Other pages, briefly

- **Dashboard** — totals and recent activity.
- **Chat** — talk to the GTM agent; when it proposes a segment, it arrives
  as a draft for your approval.
- **Websites** — sites indexed as knowledge for the agents.
- **Memory** — everything the agents remember, searchable; you can add,
  edit or delete entries, and manage contacts.
- **Tools** — a directory of researched third-party tools, honestly
  labelled *integrated*, *installable* or *reference*.
- **Deployment / Monitoring / Settings** — install status and commands,
  system health and the audit trail, and general preferences.

## 12. Appearance — switch between the Geist and Editorial themes

OpenExplee ships with two complete interface themes. Both show exactly the
same pages, buttons and data — only the look changes.

- **Geist** (the default) — clean zinc neutrals with a teal accent, set in
  the Geist typeface. It also follows your computer's dark mode: if your
  system is set to dark, Geist turns dark automatically.
- **Editorial** — a warm, paper-like canvas with ink-black buttons, DM Sans
  text and elegant serif headings.

**To switch:** use the **Theme** switcher at the bottom of the left
sidebar (two small buttons labelled *Geist* and *Editorial*), or go to
**Settings → Appearance**. The switch is instant — no reload — and your
choice is remembered: it is saved on this device immediately and also to
your account, so the same theme follows you when you log in on another
computer.
