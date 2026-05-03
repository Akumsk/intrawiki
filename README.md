# Wiki Stack

A self-hosted team wiki with AI-powered chat and document ingestion.
Built on [OtterWiki](https://otterwiki.com), [Qdrant](https://qdrant.tech), and OpenAI.

## What's Included

- **OtterWiki** — clean, git-backed Markdown wiki with a customisable UI
- **wiki-api** — lightweight FastAPI service providing:
  - `/chat` — SSE-streamed AI answers using Qdrant semantic search + GPT
  - `/ingest` — upload PDF/DOCX/Markdown → LLM structures it → pages committed to git + embedded in Qdrant
- **Qdrant** — vector store for semantic search
- **AI Chat Widget** — floating chat button embedded in every wiki page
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
│   GET  /chat    →  Qdrant search + GPT       │
│   POST /ingest  →  extract + LLM + git + embed│
└──────┬──────────────────────┬───────────────┘
       │                      │
┌──────▼──────┐   ┌───────────▼─────────────┐
│   Qdrant    │   │  wiki-data/repository/  │
│ vector store│   │  (OtterWiki git volume) │
└─────────────┘   └─────────────────────────┘
```

## Prerequisites

- Docker and Docker Compose
- OpenAI API key (for AI chat and document ingestion)

## Quick Start

```bash
# 1. Clone the repository
git clone <repo-url> wiki-stack
cd wiki-stack

# 2. Copy environment file and fill in your values
cp .env.example .env
# Edit .env: set OTTERWIKI_SECRET_KEY, OTTERWIKI_ADMIN_*, OPENAI_API_KEY

# 3. Start all services
docker compose up -d

# 4. Open the wiki
open http://localhost:8080

# 5. Log in with the admin credentials from .env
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
| `QDRANT_COLLECTION` | Qdrant collection name | `wiki` |
| `QDRANT_PORT` | Host port for Qdrant | `6333` |
| `WIKI_API_PORT` | Host port for wiki-api | `8000` |
| `WIKI_AUTHOR_NAME` | Git commit author name for ingested pages | `Wiki Bot` |
| `WIKI_AUTHOR_EMAIL` | Git commit author email for ingested pages | `wiki@example.com` |
| `WIKI_EMBEDDING_MODEL` | OpenAI embedding model | `text-embedding-3-small` |
| `WIKI_CHAT_API_URL` | **Public** URL of wiki-api as seen from the browser (e.g. `http://localhost:8000`). Internal Docker hostnames like `http://wiki-api:8000` will not work. Leave empty to disable the chat widget. | — |
| `GDRIVE_OAUTH_CLIENT_ID` | Google Drive OAuth client ID (optional) | — |
| `GDRIVE_OAUTH_CLIENT_SECRET` | Google Drive OAuth client secret (optional) | — |
| `GDRIVE_OAUTH_REFRESH_TOKEN` | Google Drive OAuth refresh token (optional) | — |

## AI Features

### Chat Widget

Every wiki page has a floating **💬** button in the bottom-right corner.

When clicked, a chat panel opens. The user types a question; wiki-api searches Qdrant
for relevant chunks, then streams a GPT-generated answer back via Server-Sent Events.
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
5. Content is embedded in Qdrant and becomes searchable via the chat widget

## OpenWebUI Integration

Import `openwebui/pipe_wiki.py` as a pipe in your OpenWebUI instance.

Set the `wiki_api_url` valve to point to your wiki-api (default: `http://wiki-api:8000/chat`)
and `wiki_browser_url` to the public URL of your OtterWiki.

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
Qdrant embeddings are stored in the named Docker volume `qdrant_data`.

Both are persisted across container restarts. To back up your wiki, simply copy the
`wiki-data/` directory and export the Qdrant volume.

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
