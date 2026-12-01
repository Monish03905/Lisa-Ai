# Lisa application

The desktop assistant source. Requirements: Windows 10/11 and Python 3.11.

Quick start from Command Prompt:

```cmd
install.cmd
copy .env.example .env
:: edit .env and set at least one provider API key, then:
start.cmd
```

`enroll-voice.cmd` is optional voice enrollment; `startup.cmd` runs once to
start Lisa at Windows sign-in.

Documentation:

- [Architecture](docs/ARCHITECTURE.md) — modules, request flow, storage
- [Configuration](docs/CONFIGURATION.md) — every environment variable
- [Security](docs/SECURITY.md) — permissions, approvals, audit log, secrets
- [Plugins](docs/PLUGINS.md) — writing and installing tools
- [Roadmap](docs/ROADMAP.md) — delivered and planned work

Run the tests with `python -m pytest tests -q` from this folder.

## What is new in 2.1

- **Owner identity** with multi-sample enrollment, replay heuristics, sessions,
  lockout, PIN and recovery code, plus a **risk-tiered authorization gateway**
  that typed chat cannot bypass.
- **Task engine** with deadlines, resume after restart and a verification event
  before a task is marked complete.
- **Local speech option** (Vosk) with VAD and `mic check` diagnostics.
- **Memory maintenance**: backup, restore, expiry, correction and document
  ingestion (`learn from <file>`).
- **Software factory**: sandbox workspaces plus git-worktree self-improvement
  branches that cannot touch `backend/security`, `backend/auth` or `config.py`.
- **Phone companion hub** and Android source in `android/LisaCompanion`
  (source only — compile it in Android Studio before use).

Useful typed commands:

```
owner status            unlock owner with pin 1234      mic check
sandbox <folder>        sandbox diff <id>              run in sandbox <id>: python -m pytest -q
self-improve <repo>     self diff <id>                 self test <id>: python -m pytest -q
learn from <document>   backup memory                  restore memories from <file>
pair my phone           device status                   send report to my phone
```

Speech audio is only sent to Google when `STT_ENGINE` selects Google recognition
(the default fallback). Set `STT_ENGINE=local` and `VOSK_MODEL_PATH` for offline
recognition.
