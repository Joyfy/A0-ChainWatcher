# Contributing to ChainWatch Sentinel

Thanks for your interest!

## Getting Started

1. Fork the repo
2. Clone your fork
3. `pip install -e ".[dev]"`
4. Copy `config.yaml.example` to `config.yaml` and configure

## Code Style

- Black formatting (`black chainwatch/ tests/`)
- Ruff linting (`ruff check chainwatch/ tests/`)
- Type hints encouraged

## Testing

```bash
pytest tests/ -v
```

## Pull Requests

- Open an issue first for major changes
- Keep PRs focused
- Add tests for new features

## Code of Conduct

Be respectful. That's it.
