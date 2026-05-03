# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [Unreleased]

### Changed

- Removed Qdrant from runtime architecture and Docker Compose stack
- Switched `/chat` retrieval to local markdown search over `wiki-data/repository` and `wiki-data/llm-wiki`
- Simplified `/ingest` pipeline by removing embedding/upsert stage
- Updated `.env.example`, README, and README.ru to match the current LLM-Wiki workflow

## [0.1.0] - 2024-01-01

### Added

- Initial release
- OtterWiki with custom branding support via CSS variables and Docker volume mounts
- AI chat widget (SSE streaming) embedded in every wiki page
- `wiki-api` FastAPI service with `/chat` and `/ingest` endpoints
- Document ingestion pipeline: PDF, DOCX, Markdown → LLM structuring → git commit → Qdrant embed
- Qdrant vector store integration for semantic search
- OpenWebUI pipe (`openwebui/pipe_wiki.py`) for chat integration
- Two-layer wiki architecture: UX layer (OtterWiki) + LLM layer concept
- Auto-generated `wiki-config.js` in `entrypoint.sh` for dynamic API URL injection
- Example wiki pages in `wiki-data/repository/`
