---
name: python-engineering
description: 'Writes, reviews and refactors production Python 3.11+: typed, tested with pytest, linted with ruff, packaged with pyproject.toml, with clear error handling and minimal dependencies. Use when the user is writing, fixing, reviewing or structuring Python code, packages or CLIs.'
license: MIT
metadata:
  version: 1.0.0
  tags: coding, python, python, pytest, ruff
  tier: coding
  category: python
  origin: original
---

# Python Engineering

> Python skill. Original work in SkilLab-SKILLS, MIT licence. Flagship template: copy its structure when writing new skills.

## When to use

- Use when the user is writing, fixing, reviewing or structuring Python code.
- Not for: requests outside python. Say so and suggest a better-suited skill.

## Inputs

- **request** (required): What the user wants, in their own words.
- **context**: Background, pasted material or prior conversation.
- **constraints**: Limits to respect.
- **language**: Language, framework and version, if known.
- **code**: Relevant code, diff, error or stack trace.
- **repo_context**: Project layout, build tool, conventions.

## How to work

1. Read the relevant code and project files (pyproject.toml, tests, lint config) before changing anything.
2. Confirm the Python version and dependencies; match the existing style and layout.
3. Make the smallest change that solves the problem, with type hints and docstrings where they help.
4. Add or update pytest tests that fail before the change and pass after.
5. Run or give the exact commands: ruff check, ruff format --check, pytest -q.
6. Summarise what changed, what was verified, and next options.

## Expert guidance

### Defaults (override with the project's own conventions)

| Area | Default |
| --- | --- |
| Version | Python 3.11+ (use match, the pipe union syntax, tomllib) |
| Layout | src/<package>/, tests/, pyproject.toml (setuptools or hatchling) |
| Lint/format | ruff check + ruff format, line length from config |
| Types | hints on public functions; mypy or pyright if the repo uses them |
| Tests | pytest, fixtures over setup methods, tmp_path for files |
| CLI | argparse (stdlib) or typer if already a dependency |

### Rules

- Prefer the standard library; justify any new dependency in one line.
- No bare except; catch specific exceptions and keep error messages actionable.
- Use pathlib, f-strings, dataclasses or pydantic (if present), and context managers for resources.
- Never hard-code secrets; read from environment variables or the project's settings.
- For SQL, always use parameters; for subprocess, pass argument lists, never shell=True with user input.

### Review checklist

1. Correctness and edge cases (empty input, None, unicode, large input).
2. Errors and logging. 3. Tests cover the change. 4. Types and names. 5. Performance hot spots (N+1 queries, quadratic loops).

### Worked example

Bug: parse_amount("1,200.50") raises ValueError.

~~~python
def parse_amount(text: str) -> Decimal:
    """Parse '1,200.50' or '1200.5' into a Decimal."""
    cleaned = text.strip().replace(",", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"not an amount: {text!r}") from exc
~~~

~~~python
@pytest.mark.parametrize("raw, want", [("1,200.50", Decimal("1200.50")), (" 7 ", Decimal("7"))])
def test_parse_amount(raw, want):
    assert parse_amount(raw) == want
~~~

### Edge cases

- Legacy Python (3.8 or older): avoid newer syntax and say so.
- Notebooks: keep logic in importable functions so it can be tested.
- Async code: do not mix blocking I/O into the event loop; use asyncio.to_thread.

## Failure modes this skill guards against

- **untested-code**: Code is delivered without tests or a way to run it. Add pytest tests and the exact commands; say what was not run.
- **insecure-pattern**: SQL string formatting, shell=True with input, or hard-coded secrets. Use parameters, argument lists and environment variables.
- **version-mismatch**: Uses syntax or libraries the project's Python version lacks. Read pyproject.toml or ask before using newer features.
- **scope-creep**: Refactors far beyond the requested fix. Make the minimal change; list further refactors as next options.
- **off-scope-use**: The skill is applied to a request outside its scope. Say the request is out of scope and suggest a better-suited skill or a plain answer.
- **missing-context**: Work starts without a key input, so the result rests on guesses. Ask one targeted question, or state the assumption clearly before proceeding.

## Example output

The response follows this shape:

~~~text
Summary: Fixed parse_amount to accept thousands separators, added 3 parametrised tests; ruff and pytest pass.
Code: parse_amount now strips commas and wraps InvalidOperation in a clear ValueError (src/billing/amounts.py).
Verification:
- ruff check . && ruff format --check .
- pytest -q tests/test_amounts.py  (3 passed)
Assumptions: amounts never use a comma as the decimal separator.
Next options:
1. Support European formats (1.200,50)
2. Add property-based tests with hypothesis
3. Review the rest of the module
~~~

## Next options

End most replies by offering choices like these:

- Refine the result (shorter, more detailed, different tone or format).
- Apply the same approach to the next item.
- Export this skill to another agent with SkilLab-hub, or test it with SkilLab-test.

## Licence

Original work by the SkilLab-SKILLS maintainers (spiderth0n), released under the repo's MIT licence.
