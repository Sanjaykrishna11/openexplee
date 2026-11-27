"""Provider catalog — the single source of truth for the Connect page.

Every provider the app can use is described here once: display label, kind,
honest cost classification (free / freemium / paid, with the basis in
`cost_note`), ranked known FREE models (best first — `free_models[0]` is
auto-selected when the provider connects), a per-provider setup-instructions
page (summary, what setup already did, exact steps, official links,
troubleshooting), its bundled local logo, and how "Connect" behaves.

Classification standard (honest): "free" = the headline path costs $0 on an
ongoing basis (free software, or a free plan built for ongoing free use);
"freemium" = a paid product with a genuine free tier/quota; "paid" = no
usable $0 path. Trial gimmicks do not count as free.

Runtime state (installed / logged in / key present / test results) lives in
registry.py + cli_bridge.py; this module is static data only.
"""
from __future__ import annotations

LOGO_DIR = "assets/logos"


def _ins(summary: str, installed: str, steps: list[str],
         links: list[tuple[str, str]], trouble: list[str]) -> dict:
    return {
        "summary": summary,
        "installed_note": installed,
        "steps": steps,
        "links": [{"label": label, "url": url} for label, url in links],
        "troubleshooting": trouble,
    }


def _fm(*entries: tuple[str, str]) -> list[dict]:
    return [{"id": model_id, "note": note} for model_id, note in entries]


CATALOG: dict[str, dict] = {
    # ------------------------------------------------------------ CLIs
    "antigravity": {
        "label": "Antigravity CLI", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "antigravity.svg",
        "cost": "free",
        "cost_note": "Free Google account with a weekly quota — no card required",
        "free_tier": "Free account with a weekly quota",
        "free_models": _fm(
            ("Gemini 3 Flash", "Default free-tier model served by Antigravity"),
            ("Gemini 3 Pro", "Free tier, tighter quota"),
            ("Claude Sonnet 4.5", "Free tier, limited availability"),
            ("GPT-OSS 120B", "Free tier open-weight model"),
        ),
        "instructions": _ins(
            "Google's Antigravity CLI (command: agy) is the successor to the "
            "Gemini CLI free path. You sign in with a Google account in your "
            "browser; the login lives in the CLI on this machine only.",
            "setup.bat installs the agy command (official PowerShell "
            "installer). Nothing is signed in yet — that part needs you.",
            ["Click Connect on this card — agy starts and opens your browser.",
             "Sign in with your Google account and approve access.",
             "Come back here: the card flips to Connected on its own "
             "(connection is proven by a test prompt, because agy does not "
             "expose a readable auth file).",
             "The best free model (Gemini 3 Flash) is selected automatically."],
            [("Antigravity", "https://antigravity.google"),
             ("Antigravity CLI docs", "https://antigravity.google/docs")],
            ["Browser did not open: run `agy` in a terminal once and sign in there, then press Refresh status.",
             "Quota reached: the free plan refills weekly; the engine falls back to the next provider in your chain meanwhile."],
        ),
    },
    "codex": {
        "label": "Codex CLI", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "codex.svg",
        "cost": "paid",
        "cost_note": "Requires a paid ChatGPT plan (Plus/Pro/Team) — no free tier",
        "free_tier": "Paid — uses your ChatGPT plan",
        "free_models": [],
        "instructions": _ins(
            "OpenAI's Codex CLI signs in with your ChatGPT account and bills "
            "against that plan. There is no free tier for Codex.",
            "setup.bat installs the codex command (npm @openai/codex).",
            ["Click Connect — `codex login` opens your browser.",
             "Sign in with the ChatGPT account that holds your paid plan.",
             "Return here; the card detects ~/.codex/auth.json and flips to Connected."],
            [("Codex CLI", "https://github.com/openai/codex"),
             ("ChatGPT plans", "https://chatgpt.com/pricing")],
            ["Signed in but not Connected: check that ~/.codex/auth.json exists, then Refresh status.",
             "Free ChatGPT accounts cannot use Codex — a paid plan is required."],
        ),
    },
    "kilo": {
        "label": "Kilo Code", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "kilo.svg",
        "cost": "free",
        "cost_note": "Free CLI (MIT) + Auto Free router routes to free models at $0",
        "free_tier": "Free — Auto Free routes to free models via Kilo Gateway",
        "free_models": _fm(
            ("kilo/kilo-auto/free", "Auto Free router — Kilo picks the best available free model"),
        ),
        "instructions": _ins(
            "Kilo Code is a free, open-source CLI (an OpenCode fork). Its Auto "
            "Free router sends prompts to free models through the Kilo "
            "Gateway, so it can cost $0 end to end.",
            "setup.bat installs the kilo command (npm @kilocode/cli).",
            ["Click Connect — `kilo auth login` opens your browser.",
             "Create/sign in to a free Kilo account (or continue with a provider key).",
             "The card detects the Kilo auth file and flips to Connected; "
             "kilo/kilo-auto/free is auto-selected as the model."],
            [("Kilo Code", "https://kilo.ai"),
             ("Kilo CLI docs", "https://kilo.ai/docs")],
            ["No account yet: Auto Free also works with several free providers you can pick inside `kilo auth login`.",
             "Not detected after login: check ~/.local/share/kilo/auth.json, then Refresh status."],
        ),
    },
    "opencode": {
        "label": "OpenCode", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "opencode.svg",
        "cost": "free",
        "cost_note": "Free/open-source software; model cost depends on the provider you connect (several are free)",
        "free_tier": "Free/open-source; uses whatever provider you configured in OpenCode",
        "free_models": _fm(
            ("auto", "OpenCode uses the provider/model you connected inside OpenCode"),
        ),
        "instructions": _ins(
            "OpenCode is a free, open-source terminal agent. It works with "
            "the provider you connect inside it — including providers with "
            "free tiers and local models.",
            "setup.bat installs the opencode command (npm opencode-ai).",
            ["Click Connect — `opencode auth login` starts the sign-in flow.",
             "Pick a provider in the flow and finish signing in / pasting a key.",
             "The card detects ~/.local/share/opencode/auth.json and flips to Connected."],
            [("OpenCode", "https://opencode.ai"),
             ("OpenCode docs", "https://opencode.ai/docs")],
            ["The login flow is interactive: if the browser step stalls, run `opencode auth login` in a terminal once, then Refresh status."],
        ),
    },
    "claude": {
        "label": "Claude Code", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "claude.svg",
        "cost": "paid",
        "cost_note": "Needs a paid Claude plan (Pro/Max) or Anthropic API billing — no free tier",
        "free_tier": "Uses your Claude account login (subscription or API billing)",
        "free_models": [],
        "instructions": _ins(
            "Anthropic's Claude Code signs in with your Claude account. "
            "Claude Code is included with paid Claude plans, or billed "
            "through the Anthropic API — there is no free tier.",
            "setup.bat installs the claude command (npm @anthropic-ai/claude-code).",
            ["Click Connect — `claude auth login` opens your browser.",
             "Sign in with your Claude account.",
             "The card detects ~/.claude/.credentials.json and flips to Connected."],
            [("Claude Code", "https://claude.com/product/claude-code"),
             ("Claude plans", "https://claude.com/pricing")],
            ["Signed in but not Connected: run `claude auth status` in a terminal to check, then Refresh status."],
        ),
    },
    "gemini": {
        "label": "Gemini CLI", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "gemini.svg",
        "cost": "freemium",
        "cost_note": "Free path: a free Gemini API key from Google AI Studio (rate-limited)",
        "free_tier": ("Free Google-login tier moved to Antigravity CLI in June "
                      "2026; Gemini CLI still works with a free Gemini API "
                      "key or a Code Assist license"),
        "free_models": _fm(
            ("gemini-2.5-flash", "Best free-tier Gemini model via an AI Studio key"),
            ("gemini-2.5-flash-lite", "Higher free quota, lighter model"),
        ),
        "instructions": _ins(
            "Google's Gemini CLI. Its old free Google-login tier moved to "
            "Antigravity CLI; today the free path is a free Gemini API key "
            "from Google AI Studio, set as the GEMINI_API_KEY env var, or a "
            "Code Assist license.",
            "setup.bat installs the gemini command (npm @google/gemini-cli).",
            ["For the free path: get a free key at Google AI Studio (link below).",
             "Set GEMINI_API_KEY in your environment, or click Connect and sign in with Google.",
             "The card checks ~/.gemini/ sign-in files and the API-key env vars."],
            [("Google AI Studio (free key)", "https://aistudio.google.com/apikey"),
             ("Gemini CLI", "https://github.com/google-gemini/gemini-cli")],
            ["For a fully free Google login, prefer Antigravity CLI (above) — that is where Google moved the free tier."],
        ),
    },
    "copilot": {
        "label": "GitHub Copilot CLI", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "copilot.svg",
        "cost": "freemium",
        "cost_note": "Copilot Free plan works (limited monthly requests); paid plans raise limits",
        "free_tier": "Works with the GitHub Copilot Free plan (limited monthly requests) and paid plans",
        "free_models": _fm(
            ("auto", "Copilot serves models per your plan; the CLI picks the default"),
        ),
        "instructions": _ins(
            "GitHub's Copilot CLI signs in with your GitHub account. The "
            "Copilot Free plan includes a limited number of CLI requests "
            "per month at $0.",
            "setup.bat installs the copilot command (npm @github/copilot).",
            ["Click Connect — `copilot login` opens your browser.",
             "Approve access with your GitHub account.",
             "The card detects the Copilot host file (or a GH_TOKEN env var) and flips to Connected."],
            [("Muse CLI", "https://github.com/github/copilot-cli"),
             ("Copilot plans", "https://github.com/features/copilot/plans")],
            ["Out of free requests: limits reset monthly on the Free plan; the engine falls back meanwhile."],
        ),
    },
    "qwen": {
        "label": "Qwen Code", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "qwen.svg",
        "cost": "freemium",
        "cost_note": "Free path: local models (Ollama/vLLM) or your own key — the free Qwen OAuth tier ended 2026-04-15",
        "free_tier": ("Free Qwen OAuth tier was discontinued on 2026-04-15; "
                      "free path today is local models via Ollama/vLLM or a BYOK key"),
        "free_models": _fm(
            ("qwen3-coder (local)", "Best free path: run Qwen3-Coder locally via Ollama"),
        ),
        "instructions": _ins(
            "Qwen Code is Alibaba's open-source CLI. Its free hosted OAuth "
            "tier was discontinued on 2026-04-15, so the honest free path "
            "is a local model through Ollama/vLLM, or your own API key.",
            "setup.bat installs the qwen command (npm @qwen-code/qwen-code).",
            ["Click Connect to start Qwen and finish its setup in the terminal it opens, or",
             "Point Qwen at a local Ollama model (free) — see the Qwen Code docs.",
             "The card checks ~/.qwen/ config and key env vars."],
            [("Qwen Code", "https://github.com/QwenLM/qwen-code")],
            ["Expecting the old free login: it was retired by Qwen on 2026-04-15 — use a local model or a key instead."],
        ),
    },
    "amazonq": {
        "label": "Amazon Q Developer CLI (legacy)", "kind": "cli",
        "badge": "Subscription CLI", "connect_kind": "cli_login",
        "logo": "amazonq.svg",
        "cost": "freemium",
        "cost_note": "Free tier: 50 agentic requests/month with a free AWS Builder ID (legacy — replaced by Kiro)",
        "free_tier": ("Free tier: 50 agentic requests/month with a free AWS "
                      "Builder ID. Deprecated — AWS replaced it with Kiro CLI"),
        "free_models": _fm(
            ("auto", "Amazon Q serves its own models per your Builder ID tier"),
        ),
        "instructions": _ins(
            "Amazon Q Developer CLI is the legacy AWS agent. AWS replaced "
            "it with Kiro CLI — new users should connect Kiro instead. "
            "Existing Q logins still work.",
            "setup.bat does not install Amazon Q (deprecated); it installs Kiro CLI guidance instead.",
            ["If q is already installed: click Connect — `q login` opens your browser.",
             "Sign in with your AWS Builder ID.",
             "The card checks the AWS SSO token cache and flips to Connected."],
            [("Kiro (the replacement)", "https://kiro.dev"),
             ("Amazon Q Developer", "https://aws.amazon.com/q/developer/")],
            ["Fresh installs: use Kiro CLI — same free Builder ID login, actively maintained."],
        ),
    },
    "goose": {
        "label": "Goose", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "goose.svg",
        "cost": "free",
        "cost_note": "Free/open-source (Apache-2.0); $0 with local Ollama models",
        "free_tier": "Free/open-source; uses whatever provider you configured in Goose, including free local Ollama models",
        "free_models": _fm(
            ("ollama (local model)", "Free path: Goose pointed at a local Ollama model"),
        ),
        "instructions": _ins(
            "Goose is a free, open-source agent (Apache-2.0). It has no "
            "account login — you configure a model provider once with "
            "`goose configure`; with Ollama that path is fully free.",
            "setup.bat installs Goose with its official Windows installer script.",
            ["Open a terminal and run `goose configure`.",
             "Pick a provider — Ollama for a free local model, or any provider you have.",
             "Come back and press Refresh status: the card detects the Goose config file."],
            [("Goose", "https://goose-docs.ai"),
             ("Goose on GitHub", "https://github.com/aaif-goose/goose")],
            ["Goose 'Connect' cannot open a browser login because Goose has none — configuration is the connection."],
        ),
    },
    "kiro": {
        "label": "Kiro CLI", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "kiro.svg",
        "cost": "freemium",
        "cost_note": "Free plan: 50 credits/month with an AWS Builder ID or social login",
        "free_tier": "Free tier: $0 plan with 50 credits/month — sign in with an AWS Builder ID or social login",
        "free_models": _fm(
            ("auto", "Kiro serves its models per plan; the free plan includes 50 credits/month"),
        ),
        "instructions": _ins(
            "AWS's Kiro CLI (the successor to Amazon Q) has a real free "
            "plan: 50 credits a month with a free AWS Builder ID or a "
            "social login.",
            "setup.bat tries winget for Kiro CLI and otherwise prints the "
            "kiro.dev link — Kiro is not distributed via npm.",
            ["Click Connect — `kiro-cli login` opens your browser.",
             "Sign in with an AWS Builder ID (free) or a social account.",
             "The card checks the AWS SSO token cache and flips to Connected."],
            [("Kiro", "https://kiro.dev"),
             ("Kiro CLI docs", "https://kiro.dev/docs/cli")],
            ["Not installed: download Kiro CLI from kiro.dev, then Refresh status."],
        ),
    },
    "aider": {
        "label": "Aider", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "aider.svg",
        "cost": "free",
        "cost_note": "Free/open-source (Apache-2.0); $0 with local Ollama models or free API keys",
        "free_tier": "Free/open-source; needs a model — free path is local Ollama models or free API keys",
        "free_models": _fm(
            ("ollama (local model)", "Free path: Aider pointed at a local Ollama model"),
        ),
        "instructions": _ins(
            "Aider is a free, open-source pair-programming CLI. It has no "
            "account login — it uses a model you configure (a local Ollama "
            "model is the free path).",
            "setup.bat installs Aider into the OpenExplee environment (pip aider-chat).",
            ["Add a model: create ~/.aider.conf.yml pointing at your model, or set a provider API key env var.",
             "For the free path, install Ollama and set the model to an Ollama model in the config.",
             "Press Refresh status: the card detects the Aider config / key env vars."],
            [("Aider", "https://aider.chat"),
             ("Aider docs", "https://aider.chat/docs")],
            ["Aider 'Connect' cannot open a browser login because Aider has none — configuration is the connection."],
        ),
    },
    "continue": {
        "label": "Continue CLI", "kind": "cli", "badge": "Subscription CLI",
        "connect_kind": "cli_login", "logo": "continue.svg",
        "cost": "free",
        "cost_note": "Free/open-source; $0 with local models or Continue Hub free models",
        "free_tier": "Free/open-source; free path is local models or Continue Hub free models",
        "free_models": _fm(
            ("local model", "Free path: Continue pointed at a local model"),
        ),
        "instructions": _ins(
            "Continue's CLI (cn) is free and open-source. It uses the "
            "models in your Continue config — local models make it fully free.",
            "setup.bat installs the cn command (npm @continuedev/cli).",
            ["Configure a model in ~/.continue/config.yaml (or via Continue Hub).",
             "Press Refresh status: the card detects the Continue config."],
            [("Continue", "https://www.continue.dev"),
             ("Continue docs", "https://docs.continue.dev")],
            ["Continue 'Connect' cannot open a browser login — its config is the connection."],
        ),
    },
    # ------------------------------------------------------------ API keys
    "openai": {
        "label": "OpenAI API", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "openai.svg",
        "cost": "paid", "cost_note": "Paid API — no free tier",
        "free_tier": "Paid (no free tier)", "free_models": [],
        "instructions": _ins(
            "OpenAI's hosted API, billed per token. No free tier.",
            "Nothing to install — this is a key-only provider.",
            ["Click Connect and paste your OpenAI API key (stored encrypted on this machine only).",
             "OpenExplee runs one tiny test call; on success the card flips to Connected."],
            [("OpenAI API keys", "https://platform.openai.com/api-keys")],
            ["Test fails with 401: the key is wrong or revoked — paste a fresh one."],
        ),
    },
    "anthropic": {
        "label": "Anthropic API", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "anthropic.svg",
        "cost": "paid", "cost_note": "Paid API — no free tier",
        "free_tier": "Paid (no free tier)", "free_models": [],
        "instructions": _ins(
            "Anthropic's hosted Claude API, billed per token. No free tier.",
            "Nothing to install — this is a key-only provider.",
            ["Click Connect and paste your Anthropic API key (stored encrypted on this machine only).",
             "A tiny test call runs; on success the card flips to Connected."],
            [("Anthropic Console", "https://console.anthropic.com/settings/keys")],
            ["Test fails with 401: check the key and that your console account has billing set up."],
        ),
    },
    "openrouter": {
        "label": "OpenRouter", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "openrouter.svg",
        "cost": "freemium",
        "cost_note": "Free models available (the :free variants); a free account key is required",
        "free_tier": "Free models available (look for :free variants); key still required",
        "free_models": _fm(
            ("meta-llama/llama-3.3-70b-instruct:free", "Strong free model on OpenRouter"),
            ("openai/gpt-oss-20b:free", "Free open-weight model on OpenRouter"),
        ),
        "instructions": _ins(
            "OpenRouter routes to many providers through one key. Models "
            "whose id ends in :free cost $0 (rate-limited).",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account at openrouter.ai and copy an API key.",
             "Click Connect, paste the key; a test call runs and the best free model is auto-selected."],
            [("OpenRouter", "https://openrouter.ai"),
             ("OpenRouter keys", "https://openrouter.ai/settings/keys")],
            ["Free models busy: :free variants are rate-limited and shared — the engine falls back to the next provider."],
        ),
    },
    "deepseek": {
        "label": "DeepSeek API", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "deepseek.svg",
        "cost": "paid", "cost_note": "No free tier — pay-as-you-go (low cost, but not free)",
        "free_tier": "Paid, low cost (no free tier)", "free_models": [],
        "instructions": _ins(
            "DeepSeek's hosted API. Very cheap, but there is no free tier, "
            "so it is classified paid here.",
            "Nothing to install — this is a key-only provider.",
            ["Click Connect and paste your DeepSeek API key.",
             "A tiny test call runs; on success the card flips to Connected."],
            [("DeepSeek Platform", "https://platform.deepseek.com/api_keys")],
            ["Balance errors: DeepSeek is prepaid — top up on the platform site."],
        ),
    },
    "groq": {
        "label": "Groq", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "groq.svg",
        "cost": "freemium",
        "cost_note": "Free developer tier with rate limits — no card required",
        "free_tier": "Free developer tier with rate limits",
        "free_models": _fm(
            ("llama-3.3-70b-versatile", "Best free-tier Groq model"),
            ("llama-3.1-8b-instant", "Fastest free-tier Groq model"),
        ),
        "instructions": _ins(
            "Groq runs open models extremely fast and offers a genuinely "
            "free developer tier — no credit card required.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account at groq.com and copy an API key.",
             "Click Connect, paste the key; a test call runs and llama-3.3-70b-versatile is auto-selected."],
            [("Groq Console", "https://console.groq.com/keys")],
            ["Rate limited: the free tier caps requests per minute/day — the engine falls back meanwhile."],
        ),
    },
    "cerebras": {
        "label": "Cerebras", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "cerebras.svg",
        "cost": "freemium",
        "cost_note": "Free tier with rate limits — very fast inference",
        "free_tier": "Free tier with rate limits — very fast inference",
        "free_models": _fm(
            ("llama-3.3-70b", "Best free-tier Cerebras model"),
        ),
        "instructions": _ins(
            "Cerebras offers a free tier with very fast inference on its "
            "wafer-scale hardware.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account at cerebras.ai and copy an API key.",
             "Click Connect, paste the key; a test call runs and the free model is auto-selected."],
            [("Cerebras Cloud", "https://cloud.cerebras.ai")],
            ["403 on test: some Cerebras endpoints need the key's free tier activated in the cloud console first."],
        ),
    },
    "github": {
        "label": "GitHub Models", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "github.svg",
        "cost": "freemium",
        "cost_note": "Free with a GitHub account (personal access token), rate-limited",
        "free_tier": "Free with a GitHub account (personal access token), rate-limited",
        "free_models": _fm(
            ("openai/gpt-4o-mini", "Best free GitHub Models pick"),
            ("openai/gpt-4o", "Also free-tier on GitHub Models, tighter limits"),
        ),
        "instructions": _ins(
            "GitHub Models gives every GitHub account free, rate-limited "
            "access to hosted models. The 'key' is a GitHub personal "
            "access token — no separate signup.",
            "Nothing to install — this is a key-only provider.",
            ["Create a personal access token on GitHub (link below; no special scopes needed for Models).",
             "Click Connect, paste the token; a test call runs and gpt-4o-mini is auto-selected."],
            [("GitHub tokens", "https://github.com/settings/tokens"),
             ("GitHub Models", "https://github.com/marketplace/models")],
            ["Rate limited: free GitHub Models quotas are small — fine for testing, tight for bulk runs."],
        ),
    },
    "huggingface": {
        "label": "Hugging Face Inference", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "huggingface.svg",
        "cost": "freemium",
        "cost_note": "Free monthly inference credits on the HF router",
        "free_tier": "Free monthly inference credits on the HF router",
        "free_models": _fm(
            ("meta-llama/Llama-3.3-70B-Instruct", "Best free-credit model on the HF router"),
        ),
        "instructions": _ins(
            "Hugging Face's router serves open models; free accounts get "
            "monthly inference credits at $0.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free HF account and an access token (link below).",
             "Click Connect, paste the token; a test call runs and the free model is auto-selected."],
            [("HF tokens", "https://huggingface.co/settings/tokens")],
            ["Credits exhausted: they refresh monthly on the free plan."],
        ),
    },
    "nvidia": {
        "label": "NVIDIA NIM", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "nvidia.svg",
        "cost": "freemium",
        "cost_note": "Free API key with build.nvidia.com credits",
        "free_tier": "Free API key with build.nvidia.com credits",
        "free_models": _fm(
            ("meta/llama-3.3-70b-instruct", "Best free-credit NIM model"),
        ),
        "instructions": _ins(
            "NVIDIA's build.nvidia.com gives a free API key with credits "
            "to try NIM-hosted models.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account at build.nvidia.com and generate an API key.",
             "Click Connect, paste the key; a test call runs and the free model is auto-selected."],
            [("build.nvidia.com", "https://build.nvidia.com")],
            ["Key format: NVIDIA keys start with nvapi- — paste the full key."],
        ),
    },
    "cloudflare": {
        "label": "Cloudflare Workers AI", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "cloudflare.svg",
        "cost": "freemium",
        "cost_note": "Free 10,000 neurons/day; your account ID goes in the base URL",
        "free_tier": "Free 10,000 neurons/day; put your account ID in the base URL",
        "free_models": _fm(
            ("@cf/meta/llama-3.3-70b-fp8-fast", "Best free-neurons Workers AI model"),
        ),
        "instructions": _ins(
            "Cloudflare Workers AI includes 10,000 free neurons per day. "
            "Its API URL contains your account ID, so this provider needs "
            "the base URL set as well as a token.",
            "Nothing to install — this is a key-only provider.",
            ["Create a Cloudflare API token with Workers AI permissions.",
             "Click Connect, paste the token, and set the base URL to "
             "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1.",
             "A test call runs; on success the card flips to Connected."],
            [("Cloudflare API tokens", "https://dash.cloudflare.com/profile/api-tokens"),
             ("Workers AI", "https://developers.cloudflare.com/workers-ai")],
            ["404 on test: the account ID in the base URL is missing or wrong — that is the usual cause."],
        ),
    },
    "mistral": {
        "label": "Mistral AI", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "mistral.svg",
        "cost": "freemium",
        "cost_note": "Free Experiment tier in La Plateforme",
        "free_tier": "Free Experiment tier in La Plateforme",
        "free_models": _fm(
            ("mistral-small-latest", "Best free-tier Mistral model"),
        ),
        "instructions": _ins(
            "Mistral's La Plateforme has a free Experiment tier for its "
            "hosted models.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account in La Plateforme and copy an API key.",
             "Click Connect, paste the key; a test call runs and the free model is auto-selected."],
            [("La Plateforme", "https://console.mistral.ai/api-keys")],
            ["Experiment tier requires opting into the free plan in the console before the key works."],
        ),
    },
    "sambanova": {
        "label": "SambaNova Cloud", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "sambanova.svg",
        "cost": "freemium",
        "cost_note": "Free tier credits for new accounts",
        "free_tier": "Free tier credits for new accounts",
        "free_models": _fm(
            ("Meta-Llama-3.3-70B-Instruct", "Best free-credit SambaNova model"),
        ),
        "instructions": _ins(
            "SambaNova Cloud gives new accounts free credits to run hosted "
            "open models at high speed.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account at cloud.sambanova.ai and copy an API key.",
             "Click Connect, paste the key; a test call runs and the free model is auto-selected."],
            [("SambaNova Cloud", "https://cloud.sambanova.ai/apis")],
            ["Credits are a starter grant — when they run out the provider is paid."],
        ),
    },
    "cohere": {
        "label": "Cohere", "kind": "api", "badge": "API key",
        "connect_kind": "api_key", "logo": "cohere.svg",
        "cost": "freemium",
        "cost_note": "Free trial key, rate-limited, non-production use only",
        "free_tier": "Free trial key, rate-limited, non-production use",
        "free_models": _fm(
            ("command-r", "Free trial-key Cohere model"),
        ),
        "instructions": _ins(
            "Cohere's free trial key is rate-limited and licensed for "
            "evaluation/non-production use — fine for testing OpenExplee, "
            "not for production traffic.",
            "Nothing to install — this is a key-only provider.",
            ["Create a free account at cohere.com and copy a trial API key.",
             "Click Connect, paste the key; a test call runs and the model is auto-selected."],
            [("Cohere dashboard", "https://dashboard.cohere.com/api-keys")],
            ["Trial keys are heavily rate-limited; expect the engine to fall back under load."],
        ),
    },
    # ------------------------------------------------------------ local
    "ollama": {
        "label": "Ollama (local)", "kind": "local", "badge": "Local",
        "connect_kind": "local_test", "logo": "ollama.svg",
        "cost": "free",
        "cost_note": "Free — models run on your own machine, no account, no key",
        "free_tier": "Free local models — runs entirely on your machine",
        "free_models": _fm(
            ("llama3.1", "Default local pick — pull with: ollama pull llama3.1"),
        ),
        "instructions": _ins(
            "Ollama runs open models entirely on your own machine. No "
            "account, no key, no cost — speed depends on your hardware.",
            "Ollama is a separate free download (not installed by setup.bat).",
            ["Install Ollama from ollama.com and start it.",
             "Pull a model: ollama pull llama3.1",
             "Click Connect here — OpenExplee probes http://localhost:11434 and tests it."],
            [("Ollama", "https://ollama.com"),
             ("Ollama models", "https://ollama.com/library")],
            ["Not reachable: make sure the Ollama app/server is running, then Refresh status."],
        ),
    },
    "llamacpp": {
        "label": "llama.cpp (local)", "kind": "local", "badge": "Local",
        "connect_kind": "local_test", "logo": "llamacpp.svg",
        "cost": "free",
        "cost_note": "Free — a local llama.cpp server on your machine, no key",
        "free_tier": "Free local server — runs entirely on your machine",
        "free_models": _fm(
            ("local-model", "Whatever GGUF model your llama.cpp server loaded"),
        ),
        "instructions": _ins(
            "A llama.cpp server running on this machine serves local "
            "models over an OpenAI-compatible API. Fully free and offline.",
            "llama.cpp is a separate free download (not installed by setup.bat).",
            ["Start your llama.cpp server (default http://localhost:8080).",
             "Click Connect — OpenExplee tests the local endpoint."],
            [("llama.cpp", "https://github.com/ggml-org/llama.cpp")],
            ["Connection refused: the server is not running, or it listens on a different port — adjust the base URL in the key form."],
        ),
    },
    # ------------------------------------------------------------ built-in
    "mock": {
        "label": "Mock provider (built-in)", "kind": "builtin",
        "badge": "Built-in", "connect_kind": "none", "logo": "",
        "cost": "free",
        "cost_note": "Built-in deterministic offline fallback — not a real AI",
        "free_tier": "Built-in offline fallback; deterministic, not a real model",
        "free_models": [],
        "instructions": _ins(
            "The mock provider is OpenExplee's built-in last resort: it "
            "keeps every flow testable with zero setup, but it is NOT a "
            "real AI and its answers are canned. Connect any provider "
            "above for real work.",
            "Built into OpenExplee — nothing to install.",
            ["No action needed — the mock activates automatically when nothing else is connected."],
            [],
            ["Seeing mock answers in agents: connect a real provider and it takes priority automatically."],
        ),
    },
}

# ------------------------------------------------------------- install specs
# How POST /api/connect/providers/{id}/install installs each CLI:
#   kind "npm"    — npm install -g <package>
#   kind "script" — the vendor's official install script (per-platform argv;
#                   a platform with no command falls back to the manual URL)
#   kind "venv"   — isolated Python venv (Aider ONLY: .venv-aider at the
#                   repo root, never the app's own .venv)
#   kind "manual" — no automated install exists; the UI shows manual_url.
INSTALL_SPECS: dict[str, dict] = {
    "claude": {"kind": "npm", "package": "@anthropic-ai/claude-code"},
    "codex": {"kind": "npm", "package": "@openai/codex"},
    "opencode": {"kind": "npm", "package": "opencode-ai"},
    "kilo": {"kind": "npm", "package": "@kilocode/cli"},
    "gemini": {"kind": "npm", "package": "@google/gemini-cli"},
    "copilot": {"kind": "npm", "package": "@github/copilot"},
    "qwen": {"kind": "npm", "package": "@qwen-code/qwen-code"},
    "continue": {"kind": "npm", "package": "@continuedev/cli"},
    "antigravity": {
        "kind": "script",
        "command_win": ["powershell", "-NoProfile", "-ExecutionPolicy",
                        "Bypass", "-Command",
                        "Invoke-WebRequest -Uri "
                        "'https://antigravity.google/cli/install.ps1' "
                        "-OutFile \"$env:TEMP\\agy_install.ps1\"; "
                        "& \"$env:TEMP\\agy_install.ps1\""],
        "command_unix": ["bash", "-lc",
                         "curl -fsSL https://antigravity.google/cli/install.sh | bash"],
        "manual_url": "https://antigravity.google",
    },
    "goose": {
        "kind": "script",
        "command_win": ["powershell", "-NoProfile", "-ExecutionPolicy",
                        "Bypass", "-Command",
                        "Invoke-WebRequest -Uri "
                        "'https://github.com/block/goose/releases/download/stable/download_cli.ps1' "
                        "-OutFile \"$env:TEMP\\goose_install.ps1\"; "
                        "& \"$env:TEMP\\goose_install.ps1\""],
        "command_unix": ["bash", "-lc",
                         "curl -fsSL https://raw.githubusercontent.com/aaif-goose/goose/main/download_cli.sh "
                         "-o /tmp/goose_download_cli.sh && "
                         "CONFIGURE=false bash /tmp/goose_download_cli.sh"],
        "manual_url": "https://goose-docs.ai",
    },
    "kiro": {"kind": "manual", "manual_url": "https://kiro.dev",
             "note": "Kiro CLI is not distributed via npm — download it "
                     "from kiro.dev (or `winget install Amazon.KiroCLI` "
                     "on Windows), then press Refresh status."},
    "amazonq": {"kind": "manual", "manual_url": "https://kiro.dev",
                "note": "Amazon Q CLI is deprecated and is not installed; "
                        "install Kiro CLI instead — same free Builder ID login."},
    "aider": {"kind": "venv", "package": "aider-chat",
              "manual_url": "https://aider.chat"},
}

for _pid, _spec in INSTALL_SPECS.items():
    if _pid in CATALOG:
        CATALOG[_pid]["install"] = _spec


def install_spec(provider_id: str) -> dict:
    entry = get(provider_id) or {}
    return entry.get("install") or {}


# Default fallback chain (engine priority). Per-CLI entries are "cli:<name>";
# the runtime skips anything not installed / not connected / keyless.
DEFAULT_CHAIN: list[str] = [
    "cli:antigravity", "cli:codex", "cli:kilo", "cli:opencode",
    "cli:claude", "cli:gemini", "cli:copilot", "cli:qwen", "cli:amazonq",
    "cli:goose", "cli:kiro", "cli:aider", "cli:continue",
    "openrouter", "groq", "cerebras", "github", "huggingface", "nvidia",
    "cloudflare", "mistral", "sambanova", "cohere",
    "ollama", "mock",
]

CLI_IDS = [pid for pid, p in CATALOG.items() if p["kind"] == "cli"]
API_IDS = [pid for pid, p in CATALOG.items() if p["kind"] == "api"]


def get(provider_id: str) -> dict | None:
    return CATALOG.get((provider_id or "").strip().lower())


def free_model_ids(provider_id: str) -> list[str]:
    entry = get(provider_id)
    if not entry:
        return []
    return [m["id"] for m in entry.get("free_models", [])]


def best_free_model(provider_id: str) -> str:
    ids = free_model_ids(provider_id)
    return ids[0] if ids else ""
