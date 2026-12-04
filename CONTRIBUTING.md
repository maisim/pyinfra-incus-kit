# Contributing

Thanks for helping. GitHub is the canonical repository: open issues and pull requests there.

## Development setup

Requirements: Python 3.11–3.14 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/maisim/pyinfra-incus-kit.git
cd pyinfra-incus-kit
uv sync --group dev
```

The integration tests need a local `incus` daemon and are skipped when the CLI is absent. The rest
of the suite runs against public pyinfra.

## Checks

```bash
uv run pytest -q
uv run mypy --config-file=pyproject.toml src
uv run prek run --all-files
uv build
uvx twine check dist/*
```

The CI runs the same checks on Python 3.11 through 3.14 against public PyPI, then smoke-tests the
built wheel and its `incus`/`lxc` entry points.

## Pull requests

- Keep one focused change per pull request.
- Target `main`; `<major>.x` branches are maintenance lines, not development branches.
- Add or update tests for behavior changes.
- Update `README.md` and `CHANGELOG.md` for user-facing changes.
- Use the project's conventional commit style (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- Keep code, documentation, and commit messages in English.
- Never commit secrets: `detect-secrets` runs in the pre-commit suite. <!-- pragma: allowlist secret -->

GitHub Actions must be green before a pull request is merged.
