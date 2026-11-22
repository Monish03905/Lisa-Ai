# Lisa — desktop AI assistant for Windows

[![CI](https://github.com/Monish03905/Lisa-Ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Monish03905/Lisa-Ai/actions/workflows/ci.yml)

Lisa 2.0 is a local-first Windows assistant with a native chat window, wake-word
voice control, persistent memory, autonomous task execution, and a security model
that asks before it acts. It speaks English and Indian languages, can use cloud or
fully local models, and never pretends an action succeeded when a tool did not
report it.

## Highlights

- **Multi-provider AI brain** — Gemini, OpenAI, Anthropic, Ollama and LM Studio with
  fallback, retries, streaming, per-task profiles and token/cost tracking.
- **Persistent memory** — SQLite-backed facts and preferences with hybrid semantic
  and keyword retrieval, editing, deletion and conversation summaries.
- **Autonomous tasks** — a planner turns a goal into tool steps; the orchestrator
  enforces permissions, checkpoints, cancellation and verified results.
- **Real desktop control** — apps, windows, keyboard/mouse, screenshots, OCR,
  clipboard, browser automation, safe file operations and allow-listed shell.
- **Email, calendar and meetings** — IMAP/SMTP email, a local iCalendar file, and
  recorded meeting notes saved as markdown.
- **Voice** — “Hey Lisa”, English/Telugu/Hindi/Tamil/Kannada and Roman Telugu,
  optional speaker matching, interruptible TTS with personalities.
- **Native UI** — chat with streaming and markdown, tasks, dashboard, memory and
  settings tabs, themes, voice visualizer and emergency stop.
- **Security by default** — permission policy, approval prompts, dangerous-command
  blocker, path restrictions, secret redaction, audit log and prompt-injection
  guards. See [docs/SECURITY.md](lisa/docs/SECURITY.md).

## Install

Requirements: Windows 10/11, Python 3.11, a microphone and speakers.

```cmd
git clone https://github.com/Monish03905/Lisa-Ai.git
cd Lisa-Ai
lisa\install.cmd
```

Then:

1. Edit `lisa\.env` and set at least `GOOGLE_API_KEY` (or another provider) and
   `USER_NAME`. Every option is documented in
   [docs/CONFIGURATION.md](lisa/docs/CONFIGURATION.md).
2. Enroll your voice once with `lisa\enroll-voice.cmd` (optional; typed chat and
   dictation work without it).
3. Start Lisa with `lisa\start.cmd`.
4. Optional: run `lisa\startup.cmd` once to start minimized at sign-in.

## Useful commands

| Say or type | What happens |
| --- | --- |
| `Hey Lisa, open YouTube` | Opens the site |
| `Remember that I prefer dark tea` | Stores a durable memory |
| `What do you remember about tea` | Retrieves relevant memories |
| `Research the new Python release` | Multi-page research with a cited summary |
| `Remind me daily at 08:00 to stretch` | Creates a recurring reminder |
| `Start a background task to organise my downloads` | Plans and runs in the background |
| `Check my email` | Lists recent mail from the configured mailbox |
| `Send email to a@b.com subject Status body All good` | Sends after approval |
| `Add calendar event Dentist at tomorrow 09:00` | Adds a real calendar event |
| `Take meeting notes for 10 minutes` | Records, transcribes and summarises |
| `What's on my screen?` | Screenshot + OCR + vision model |
| `Show dashboard` / `status` | Providers, memories, tasks, schedules, emergency state |
| `Emergency stop` | Cancels work and blocks automation until `resume` |

## Security

Lisa defaults to `allow` for reads and `ask` for writes, sends, power actions,
recording and shell commands. Approvals show the exact arguments with secrets
redacted. API keys live only in `.env`/`credentials.json`, both ignored by Git.
Read the full model, including limits, in [docs/SECURITY.md](lisa/docs/SECURITY.md).

## Architecture and docs

- [Architecture](lisa/docs/ARCHITECTURE.md)
- [Security](lisa/docs/SECURITY.md)
- [Plugins and skills](lisa/docs/PLUGINS.md)
- [Configuration](lisa/docs/CONFIGURATION.md)
- [Roadmap](lisa/docs/ROADMAP.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

## Development

```cmd
cd lisa
python -m venv .venv-runtime
.venv-runtime\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv-runtime\Scripts\python.exe -m pytest tests -q
```

The suite covers routing, memory, orchestration, security, plugins, voice helpers,
email, calendar, meetings and command handling. CI runs the same command on
Windows with Python 3.11.

## Repository layout

```
lisa/            application, tests, plugins and docs
.github/         CI workflow
credentials.example.json   placeholder only
```

## Privacy

Speech recognition audio is sent to Google unless Whisper is installed locally.
AI prompts go to the configured provider; local Ollama/LM Studio keep them on the
machine. Meeting audio and transcripts stay in `~/LisaProjects/Meetings`.
Speaker enrolment stores an embedding, not raw recordings.

## License

MIT — see [LICENSE](LICENSE).
