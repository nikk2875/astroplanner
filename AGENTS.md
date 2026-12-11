# AGENTS.md

## Setup
- Assume `uv` and `git` are already there.
- Declare app name in `pyproject`, run app with `uv run <app-name>`. Fallback to `uv run python -m <package>` if needed.
- Configurations are defined in `pyproject.toml`.

## Folders Layout
- `src/<package>/` — code
- `tests/` — tests
- `plans/` — coding agent plans

## Coding instructions
- Use Python 3.13+.
- Type hints on function signatures.
- Formatting/linting is Ruff's job — don't hand-format.
- Standard library first; add a dependency only if it clearly earns it and always request approval.
- f-strings, `pathlib` over `os.path`, `logging` over `print`.
- Typecheck: `uv run mypy src`

## Testing instructions
- `tests/` is mirroring the `src/` layout.
- Target a single test: `uv run pytest tests/<path>::<test_name>`
- Add a test for every bug fix and any important code change.

## Definition of done
All must pass before reporting completion:
- `uv run ruff check .` — no errors
- `uv run ruff format --check .` — no reformatting needed
- `uv run mypy src` — no errors
- `uv run pytest` — all tests pass

## Chatting instructions
- Keep changes small and focused; do not refactor unless requested.
- If a package's release date is later than your training cutoff, use web search.
- When answering or when in planning be short and precise.
- Do not include any type of code or object creation in your planning unless you are asked to.
