# Brand Logo Manifest — OpenExplee

All logos are bundled locally in this directory for the local-first/offline app.
No logo is hotlinked at runtime. Official files keep their original shape and
colors as downloaded. Providers with no obtainable official SVG use a plain
wordmark fallback (brand name as text, `currentColor`) — no invented glyphs.

Generated: 2026-11-26

| Provider id | File | Source type | Source URL used |
|---|---|---|---|
| antigravity | antigravity.svg | wordmark fallback | — (simple-icons: no `antigravity` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/google/antigravity/main/logo.svg` 404) |
| codex | codex.svg | wordmark fallback | — (intended as a copy of the OpenAI glyph, but OpenAI is not in simple-icons develop — `openai` slug 404 — and the official-repo quick fetch 404'd, so no official glyph was obtainable; see `openai` note) |
| claude | claude.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/claude.svg |
| opencode | opencode.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/opencode.svg |
| kilo | kilo.svg | wordmark fallback | — (simple-icons: no `kilo` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/Kilo-Org/kilocode/main/assets/logo.svg` 404). Wordmark text: "Kilo Code" |
| gemini | gemini.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/googlegemini.svg |
| copilot | copilot.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/githubcopilot.svg |
| qwen | qwen.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/qwen.svg (title "QWen" — the actual Qwen mark; the `alibabacloud` slug was rejected because it is the generic Alibaba Cloud mark, not Qwen) |
| amazonq | amazonq.svg | wordmark fallback | — (simple-icons: no `amazonq` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/aws/amazon-q-developer-cli/main/logo.svg` 404). Wordmark text: "Amazon Q" |
| kiro | kiro.svg | wordmark fallback | — (simple-icons: no `kiro` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/kirodotdev/Kiro/main/logo.svg` 404) |
| goose | goose.svg | wordmark fallback | — (simple-icons: no `goose` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/block/goose/main/ui/desktop/src/images/goose.svg` 404) |
| aider | aider.svg | official repo | https://raw.githubusercontent.com/Aider-AI/aider/main/aider/website/assets/logo.svg (only change: XML `<?xml …?>` prolog stripped so the file starts with `<svg`; artwork unchanged) |
| continue | continue.svg | wordmark fallback | — (simple-icons: no `continue`/`continuedev` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/continuedev/continue/main/extensions/vscode/icon.svg` 404) |
| openai | openai.svg | wordmark fallback | — (simple-icons develop no longer ships OpenAI: `openai` slug 404 and no OpenAI entry in `data/simple-icons.json` except "OpenAI Gym"; official repo quick fetch `https://raw.githubusercontent.com/openai/openai-python/main/logo.svg` 404) |
| anthropic | anthropic.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/anthropic.svg |
| openrouter | openrouter.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/openrouter.svg |
| deepseek | deepseek.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/deepseek.svg |
| groq | groq.svg | wordmark fallback | — (simple-icons: no `groq` slug, 404, and no Groq entry in `data/simple-icons.json`; official repo quick fetch `https://raw.githubusercontent.com/groq/groq-python/main/logo.svg` 404) |
| cerebras | cerebras.svg | wordmark fallback | — (simple-icons: no `cerebras` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/Cerebras/cerebras-cloud-sdk-python/main/logo.svg` 404) |
| github | github.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/github.svg (also used for GitHub Models) |
| huggingface | huggingface.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/huggingface.svg |
| nvidia | nvidia.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/nvidia.svg |
| cloudflare | cloudflare.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/cloudflare.svg |
| mistral | mistral.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/mistralai.svg |
| sambanova | sambanova.svg | wordmark fallback | — (simple-icons: no `sambanova` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/sambanova/ai-starter-kit/main/logo.svg` 404). Wordmark text: "SambaNova" |
| cohere | cohere.svg | wordmark fallback | — (simple-icons: no `cohere` slug, 404, and no Cohere entry in `data/simple-icons.json`; official repo quick fetch `https://raw.githubusercontent.com/cohere-ai/cohere-python/main/logo.svg` 404) |
| ollama | ollama.svg | simple-icons CC0 | https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/ollama.svg |
| llamacpp | llamacpp.svg | wordmark fallback | — (simple-icons: no `llamacpp` slug, 404; official repo quick fetch `https://raw.githubusercontent.com/ggml-org/llama.cpp/master/media/llama-cpp.svg` 404). Wordmark text: "llama.cpp" |

## Summary

- **Official files (15):** claude, opencode, gemini, copilot, qwen, anthropic,
  openrouter, deepseek, github, huggingface, nvidia, cloudflare, mistral,
  ollama (all simple-icons CC0) + aider (official repo).
- **Wordmark fallbacks (13):** antigravity, codex, kilo, amazonq, kiro, goose,
  continue, openai, groq, cerebras, sambanova, cohere, llamacpp.
- All 28 files verified: non-empty, start with `<svg`, contain `</svg>`.
- Wordmark format: `viewBox="0 0 120 24"`, `<text>` with
  `font-family="Arial, Helvetica, sans-serif"`, `font-weight="600"`,
  `font-size="15"`, `fill="currentColor"`. No invented glyph marks.
