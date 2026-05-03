# wiki-data — Two-Layer Wiki Architecture

This directory holds all wiki content and implements the **two-layer LLM-Wiki** concept
described by Andrej Karpathy in his [LLM-Wiki gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).

---

## Layer 1 — UX Layer: `repository/`

Human-readable Markdown pages edited directly through the OtterWiki UI.
This is what users browse and edit.

```
repository/
├── index.md           # Auto-maintained index (updated by wiki-api on ingest)
├── log.md             # Ingestion log (updated by wiki-api on ingest)
├── getting-started.md # Example page
└── <slug>/            # Entity sub-pages (created during document ingestion)
    └── <entity>.md
```

**How it works:**
- OtterWiki mounts this directory as its Git-backed repository
- Every page edit in the OtterWiki UI creates a git commit
- The `wiki-api /ingest` endpoint also writes and commits pages here

---

## Layer 2 — LLM Layer: `llm-wiki/` (optional)

An internal structured layer for AI reasoning — not shown in the UI.
Follows the Karpathy LLM-Wiki pattern: source maps, overviews, contradiction logs.

```
llm-wiki/
├── source-map.md      # Maps each page to its source document
├── overview.md        # High-level summary of the entire knowledge base
├── contradictions.md  # Detected contradictions between pages
└── log.md             # Structured processing history
```

**Key idea:** The UX layer (repository/) is for humans; the LLM layer (llm-wiki/) is
for AI agents. When the AI answers a question, it reads context from Qdrant (which
was populated from the repository layer). Advanced agents can also read the llm-wiki
layer to understand the structure and quality of the knowledge base.

---

## Further Reading

- [Karpathy's LLM-Wiki concept](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
- [OtterWiki documentation](https://otterwiki.com)
