# Wiki Stack

A self-hosted team wiki with AI-powered chat and document ingestion.
Built on [OtterWiki](https://otterwiki.com) and OpenAI.

## What's Included

- **OtterWiki** — clean, git-backed Markdown wiki with a customisable UI
- **wiki-api** — lightweight FastAPI service providing:
  - `/chat` — SSE-streamed AI answers grounded in local LLM-Wiki markdown layers (`wiki-data/repository` + optional `wiki-data/llm-wiki`) + GPT
  - `/ingest` — upload PDF/DOCX/Markdown → LLM structures it → pages committed to git
- **AI Chat Widget** — floating chat button embedded in every wiki page
- **OpenWebUI** — web AI workspace for the wiki assistant and text prompts
- **OpenWebUI Pipe** — ready-to-use pipe for OpenWebUI integration

## Architecture

```
┌─────────────────────────────────────────────┐
│                  Browser                     │
│  OtterWiki UI  +  AI Chat Widget (custom.js) │
└──────────────────┬──────────────────────────┘
                   │ SSE  /chat
┌──────────────────▼──────────────────────────┐
│               wiki-api (FastAPI)             │
│   GET  /chat    →  local markdown retrieval + GPT │
│   POST /ingest  →  extract + LLM + git            │
└──────┬──────────────────────┬──────────────────────┘
  │                      │
┌──────▼──────────────┐  ┌────▼───────────────────┐
│ wiki-data/repository│  │ wiki-data/llm-wiki    │
│ human wiki pages    │  │ structured AI metadata │
└─────────────────────┘  └────────────────────────┘
```

## Prerequisites

- Docker and Docker Compose
- OpenAI API key (for AI chat and document ingestion)
- Docker Desktop (or Docker Engine) must be running before `docker compose up`

## Quick Start

```bash
# 1. Clone the repository
git clone <repo-url> wiki-stack
cd wiki-stack

# 2. Copy environment file and fill in your values
cp .env.example .env
# Edit .env: set OTTERWIKI_SECRET_KEY, OTTERWIKI_ADMIN_*, OPENAI_API_KEY

# 3. Start all services
docker compose up -d --build

# 4. Open the wiki
http://localhost:8080

# 5. Open OpenWebUI
http://localhost:3000

# 6. Log in to wiki with the admin credentials from .env
```

Windows PowerShell for step 2:

```powershell
Copy-Item .env.example .env
```

That's it. The AI chat widget appears in the bottom-right corner of every wiki page.

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `OTTERWIKI_SECRET_KEY` | Flask secret key — change to a random value | `change-me-to-random-secret` |
| `OTTERWIKI_SITE_NAME` | Wiki site name shown in the navbar | `My Wiki` |
| `OTTERWIKI_ADMIN_EMAIL` | Admin user email | `admin@example.com` |
| `OTTERWIKI_ADMIN_NAME` | Admin user display name | `Admin` |
| `OTTERWIKI_ADMIN_PASSWORD` | Admin user password | `change-me` |
| `OTTERWIKI_PORT` | Host port for OtterWiki | `8080` |
| `OPENAI_API_KEY` | OpenAI API key — required for AI features | — |
| `WIKI_API_PORT` | Host port for wiki-api | `8000` |
| `OPENWEBUI_PORT` | Host port for OpenWebUI | `3000` |
| `WIKI_AUTHOR_NAME` | Git commit author name for ingested pages | `Wiki Bot` |
| `WIKI_AUTHOR_EMAIL` | Git commit author email for ingested pages | `wiki@example.com` |
| `WIKI_CHAT_API_URL` | **Public** URL of wiki-api as seen from the browser (e.g. `http://localhost:8000`). Internal Docker hostnames like `http://wiki-api:8000` will not work. Leave empty to disable the chat widget. | — |

## AI Features

### Chat Widget

Every wiki page has a floating chat button in the bottom-right corner.

When clicked, a chat panel opens. The user types a question; wiki-api retrieves relevant
markdown context from `wiki-data/repository/` and `wiki-data/llm-wiki/`, then streams a
GPT-generated answer back via Server-Sent Events.
Source pages are shown as clickable links above the answer.

The widget reads its API URL from `window.WIKI_CONFIG.chatApiUrl`, which is generated
by `entrypoint.sh` from the `WIKI_CHAT_API_URL` environment variable.

### Document Ingestion

Upload any PDF, DOCX, or Markdown file to the `/ingest` endpoint:

```bash
curl -X POST http://localhost:8000/ingest \
  -F "file=@policy.pdf" \
  -F "source_name=Vacation Policy"
```

**What happens:**
1. Text is extracted from the file
2. GPT structures it into slug / title / tags / summary_md / entity sub-pages
3. Markdown files are written to `wiki-data/repository/` and committed to git
4. Pages appear instantly in OtterWiki
5. New pages become available to chat retrieval immediately

## OpenWebUI Integration

Import `openwebui/pipe_wiki.py` as a pipe in your OpenWebUI instance.

The pipe is intentionally minimal: it sends only the user text question to `/chat`
and streams back plain text tokens. No URL analysis or external link processing is used.

OpenWebUI is started by this repository's `docker compose` and is available at
`http://localhost:3000` by default.

Where to set the address:
1. Open OpenWebUI at `http://localhost:3000`
2. Go to Pipelines / Functions and import `openwebui/pipe_wiki.py`
3. In pipe valves set `wiki_api_url` to your chat endpoint:
  - `http://wiki-api:8000/chat` when OpenWebUI runs in this compose stack (default)
  - `http://localhost:8000/chat` when OpenWebUI runs outside Docker

## Customisation

### Branding

Edit `otterwiki/custom/custom.css` and change the CSS variables in `:root`:

```css
:root {
    --wiki-primary: #4A90D9;       /* main accent colour */
    --wiki-primary-light: #A8D1F0; /* light accent */
    --wiki-primary-pale: #F0F7FF;  /* background tint */
    --wiki-primary-dark: #2E6DAD;  /* hover / dark accent */
}
```

### Logo

To use a custom logo, place your image in `otterwiki/custom/` and configure OtterWiki's
`SITE_LOGO` setting (see OtterWiki docs).

### Chat Widget Text

Edit `otterwiki/custom/customBody.html` to change the chat panel title or placeholder text.

## Data and Persistence

Wiki pages are stored in `wiki-data/repository/` as plain Markdown files under git version control.

The optional LLM metadata layer is stored in `wiki-data/llm-wiki/`.

Both are persisted across container restarts. To back up your wiki, simply copy the
`wiki-data/` directory.

## Two-Layer Architecture

This project implements the **LLM-Wiki** concept (see [wiki-data/README.md](wiki-data/README.md)):

- **Layer 1 (UX)** — `wiki-data/repository/`: human-readable pages in OtterWiki
- **Layer 2 (LLM)** — `wiki-data/llm-wiki/` (optional): structured metadata for AI agents

See [Andrej Karpathy's LLM-Wiki gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
for the original concept.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
