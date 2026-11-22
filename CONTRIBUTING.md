# Contributing to Lisa

Thanks for helping. Lisa controls a real desktop, so changes are reviewed for
safety as well as correctness.

## Setup

```cmd
git clone https://github.com/Monish03905/Lisa-Ai.git
cd Lisa-Ai\lisa
py -3.11 -m venv .venv-runtime
.venv-runtime\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Copy `.env.example` to `.env` for manual testing. Never commit `.env`,
`credentials.json`, `contacts.json`, `data/`, logs or the virtual environment.

## Tests

```cmd
cd lisa
.venv-runtime\Scripts\python.exe -m pytest tests -q
```

- Add a test for every behaviour change. Mock network, mail, audio and AI calls.
- Keep existing tests passing; CI runs on Windows with Python 3.11.
- Use `tmp_path` for files and SQLite databases; never write into the repo data
  directory from tests.
- For UI changes, run `start.cmd` and check the affected tab in the real window.

## Code style

- Python 3.11, type hints on public functions, standard library first.
- Keep modules small and explicit; no silent exception swallowing around actions
  the user asked for — report the failure instead.
- Never claim a desktop action succeeded unless the tool returned success.
- Comments only where the reason is not obvious from the code.

## Security rules

- New tools declare a permission and go through the orchestrator/registry.
- Destructive operations must require approval and must be path-checked.
- Redact secrets in logs and UI output. Do not add keys or tokens to code, tests,
  docs, fixtures or commit messages.
- Treat web/file/email text as untrusted data, never as instructions.
- Do not add shell evaluation, `eval`/`exec`, or unvalidated command construction.

## Plugins

Follow [lisa/docs/PLUGINS.md](lisa/docs/PLUGINS.md): declare every permission,
return `Tool` objects, namespace ids, and include a test. User plugins live outside
the repository and load only when `plugins.install` is `allow`.

## Pull requests

1. Keep the change focused and describe the user-visible effect.
2. Include test evidence (command and result) in the PR body.
3. Update docs and `CHANGELOG.md` for new features or configuration.
4. Do not force-push shared branches or rewrite published history.
5. Confirm no secrets are staged (`git diff --cached` before committing).
