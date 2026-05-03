# Contributing

Thank you for considering a contribution to Wiki Stack!

## Getting Started

1. Fork the repository on GitHub
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make your changes
4. Commit with a descriptive message: `git commit -m "feat: add X"`
5. Push to your fork: `git push origin feature/my-feature`
6. Open a Pull Request

## Development Setup

```bash
cp .env.example .env
# Fill in OPENAI_API_KEY and other required values
docker compose up -d
```

The stack will be available at `http://localhost:8080`.

## Code Style

- Python: follow PEP 8, use type hints
- Keep functions small and focused
- Add docstrings to public functions and classes

## Reporting Issues

Open an issue on GitHub with:
- A clear description of the problem
- Steps to reproduce
- Expected vs actual behaviour
- Docker and OS version

## Pull Request Guidelines

- Keep PRs focused on a single change
- Update documentation if behaviour changes
- Test your changes with `docker compose up --build`
- Describe what the PR does and why in the description

## Commit Message Format

We follow a simplified Conventional Commits style:

```
<type>: <short description>

<optional body>
```

Types: `feat`, `fix`, `docs`, `refactor`, `chore`

Examples:
- `feat: add PDF ingestion support`
- `fix: correct SSE stream flush on error`
- `docs: update quick start in README`
