# Getting Started

Welcome to your team wiki. This page explains the basics of using and contributing to the knowledge base.

## Browsing the Wiki

Use the **Page Index** in the left sidebar to navigate between pages.

You can also use the search bar at the top to find pages by keyword.

## Editing Pages

1. Open any page
2. Click the **Edit** button in the top right
3. Write content using [Markdown syntax](https://commonmark.org/help/)
4. Click **Save** — the change is committed to git automatically

## Creating New Pages

Two ways to create a page:

- **From the UI** — click "Create Page" in the navigation menu
- **Via internal link** — type `[[page-name]]` in any page; click the link to create it

## AI Chat Assistant

A chat assistant is available in the bottom-right corner of every page.

Click the **💬** button to open the chat panel. Ask questions in natural language —
the assistant searches the knowledge base and returns sourced answers.

> The chat requires `OPENAI_API_KEY` and a running `wiki-api` + `qdrant` service.
> See the main README for setup instructions.

## Document Ingestion

You can ingest PDF, DOCX, or Markdown files via the `wiki-api`:

```bash
curl -X POST http://localhost:8000/ingest \
  -F "file=@your-document.pdf" \
  -F "source_name=Your Document Name"
```

The API will:
1. Extract text from the document
2. Structure it into wiki pages via GPT
3. Write the pages to the git repository
4. Embed the content in Qdrant for AI search

## Markdown Tips

| Syntax | Result |
|--------|--------|
| `# Heading` | Large heading |
| `## Heading` | Medium heading |
| `**bold**` | **bold** |
| `*italic*` | *italic* |
| `` `code` `` | `code` |
| `[[page-name]]` | Internal wiki link |
| `- item` | Bullet list |

## Notes and Callouts

OtterWiki supports notice blocks:

```
[[note]]
This is a note.
[[/note]]
```

[[note]]
Use notes to highlight important information for readers.
[[/note]]
