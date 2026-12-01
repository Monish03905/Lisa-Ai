# Lisa architecture

Lisa 2.0 is a Windows desktop assistant built around one shared `AssistantContext`.
The voice loop, the native window and scheduled jobs all call the same services, so
permissions, memory, auditing and cancellation behave the same everywhere.

## Layers

| Layer | Package | Responsibility |
| --- | --- | --- |
| Entry points | `run.py`, `backend/integrated_app.py`, `backend/desktop_app.py`, `backend/assistant.py` | Start the tray/window, build `AssistantContext`, run the voice loop |
| Command routing | `backend/commands.py` | Deterministic commands first (apps, sites, hardware, memory, reminders, tasks), AI fallback last |
| Orchestration | `backend/core` | Tool registry, planner, orchestrator, task manager, scheduler, `AssistantContext` |
| AI | `backend/ai` | Provider adapters, multi-provider router, task profiles, embeddings, usage/cost accounting |
| Memory | `backend/memory` | SQLite store plus hybrid retrieval and conversation summarisation |
| Agents | `backend/agents` | System, research, coding, vision, browser and memory agents over shared tools |
| Automation | `backend/automation` | Input, windows, screenshots, OCR, browser control, safe file access, email, calendar, meeting notes |
| Voice | `backend/voice` | Wake word, VAD, language detection, Google/Vosk recognition, interruptible TTS |
| Security | `backend/security` | Owner identity, authorization gateway, permission policy, validator, redaction, audit, emergency stop |
| Devices | `backend/devices` | Phone companion hub: pairing, tokens, message queue |
| Factory | `backend/factory` | Sandboxed project workspaces and self-improvement git worktrees |
| Plugins | `backend/plugins` | Loads tool plugins with declared permissions |
| Legacy skills | `backend/skills` | Existing desktop/browser/hardware/WhatsApp/artifact features and built-in tool registration |

## Request flow

```
voice / typed text
      |
      v
commands.process_command()
      |  wake-word strip, Roman-Telugu/Hindi normalisation
      |  1. close/open Windows apps
      |  2. assistant context handlers (memory, agents, reminders, tasks, status, emergency)
      |  3. WhatsApp / YouTube / websites / web search
      |  4. hardware, weather, volume, brightness
      |  5. AI fallback
      v
AssistantContext.chat()  ->  MemoryEngine.system_with_context()
      |                      (memories + preferences + conversation summary)
      v
AIRouter.ask()  ->  preferred provider -> AI_ORDER fallback -> remaining providers
      |  retries on retryable errors, streaming callbacks, usage recording
      v
answer returned and stored in conversation history
```

Explicit task requests ("plan and ...", "work this out ...") go to
`AssistantContext.run_task()`, which uses the planner and orchestrator:

```
goal -> Planner.plan() -> strict JSON steps -> Orchestrator.run()
                                                   | permission check (allow / ask / deny)
                                                   | approval callback when needed
                                                   | tool execution with retry-once tools
                                                   | audit log + task/step persistence
                                                   | cancellation and emergency checks
                                                   v
                                            final answer from verified results
```

Before every tool call the orchestrator asks the `AuthorizationGateway` first
(risk tier and owner session) and then the permission policy. A gateway block
stops the task; `needs_confirmation` adds an approval requirement even when the
policy would allow the call. This is how typed text, voice, API calls, agents and
automation all share one authorization path.

## AI router

`backend/ai/router.py` builds adapters for Gemini, OpenAI, Anthropic, Ollama and
LM Studio. Provider order is: the `AI_PROVIDER` choice, then `AI_ORDER`, then any
remaining configured provider. Availability is cached for 30 seconds.

- Vision requests skip providers without image support.
- `AI_PREFER_LOCAL` (or a `private`/`local` task) puts Ollama/LM Studio first.
- Retryable provider errors are retried up to `AI_MAX_RETRIES` with short backoff.
- Task profiles set temperature and token limits per task (`chat`, `plan`, `coding`,
  `summary`, `vision`, `research`).
- `AI_STREAMING` enables token callbacks; the window renders them live.
- Every result reports `Usage` (tokens, estimated cost) to the memory engine, which
  stores it in the `usage` table and powers `usage_report`.

Embeddings prefer Gemini/OpenAI when configured and fall back to a deterministic
local hash embedder, so memory search always works offline.

## Memory engine

`backend/memory/store.py` is a SQLite database (WAL mode) holding memories,
conversations, messages, tasks, task steps, schedules, usage, preferences and
projects. `backend/memory/engine.py` adds:

- **Hybrid retrieval** – 58% semantic similarity, 27% keyword overlap, 10% stored
  importance, 5% recency, with a small exact-substring boost.
- **De-duplication** – identical or ≥0.94-similar memories are merged instead of
  duplicated.
- **Editable memory** – content and importance can be edited from the Memory tab;
  deletion is a separate, approval-gated permission.
- **Context injection** – relevant memories, preferences and the conversation
  summary are added to the system prompt, capped by `MEMORY_CONTEXT_LIMIT`.
- **Summarisation** – after `MEMORY_SUMMARIZE_AFTER` messages the older part of a
  conversation is summarised and kept as context.
- **Usage accounting** – tokens and estimated USD cost per provider/model/task.

## Tasks, scheduling and agents

`TaskManager` persists every task and step, runs work in a thread pool, and supports
cancellation. `Scheduler` supports one-off and daily schedules
(`in 20 minutes`, `18:30`, `tomorrow 09:00`, `daily 08:00`, ISO timestamps) and can
run any prompt through the normal command pipeline. A daily briefing is scheduled
when `DAILY_BRIEFING_ENABLED` is on.

Agents (`backend/agents`) are thin roles over the shared tool registry. Besides
system, research, coding, vision, browser and memory, the specialist set includes
planner, debugger, tester, security reviewer, documentation, windows and a
supervisor. The supervisor picks a specialist from the request
(`backend/agents/specialists.py`) and delegates with an audit record. Agents can be
called explicitly (`ask the tester agent to ...`) or selected by the planner.

### Task lifecycle

Tasks move through `planning`, `waiting_for_approval`, `running`, `verifying`,
`paused`, `failed`, `cancelled` and `completed`. Each task has a deadline
(`TASK_TIMEOUT_SEC`); expired steps fail the task instead of hanging. On startup,
tasks that were active are marked `paused` with an "interrupted by restart" error
and can be resumed with `resume task N`, which skips completed steps and replays
their recorded observations.

## Owner identity and authorization gateway

`backend/security/owner.py` keeps the enrolled voice profile, a salted PIN and a
recovery code in `data/owner.json`. Enrollment takes several microphone samples,
stores only the speaker embedding, applies a configurable threshold, rejects
unknown speakers, detects replayed recordings by fingerprint window, locks after
repeated failures and issues time-limited sessions. Speaker matching is a
convenience gate, not anti-spoofing; the status text says so explicitly.

`backend/security/gateway.py` classifies every permission into LOW, MEDIUM or HIGH
risk and is consulted before the policy in both the orchestrator (agents,
automation, generated plans) and typed/voice commands. HIGH-risk actions require
an owner session **and** approval, so typing a command cannot bypass owner
authorization. Every allow, block and confirmation request is audited.

## Device hub

`backend/devices/hub.py` is a stdlib HTTP server (no external dependencies) bound
to `DEVICE_HUB_HOST`/`DEVICE_HUB_PORT` (loopback by default). Pairing uses a
six-digit code with a five-minute TTL and a single use; the phone receives a random
token and only its SHA-256 hash is persisted (`data/devices.json`). `GET /health`
is the only unauthenticated route. Messages are queued per device and delivered
with long polling (`GET /messages?since=...&wait=...`), so a phone that reconnects
offline still receives pending reports. Devices can be revoked; revoking deletes
the token hash.

## Software factory and self-improvement

`backend/factory/workspace.py` copies a project into `data/factory/<id>/work`
(skipping `.git`, `node_modules`, virtualenvs, caches and build output) and keeps
a pristine `base` copy. It lists changed files, rolls back, and runs approved
commands with `shell=False`, a timeout and captured output. Nothing in the user's
original tree is modified, and model-generated code is never executed
automatically.

`backend/factory/self_improve.py` uses `git worktree` to create a dedicated
`lisa/self-*` branch under `data/factory/self`, so Lisa can propose, test and
commit changes without touching the checked-out branch. Commits that modify
`backend/security`, `backend/auth` or `config.py` are refused, which keeps the
authentication system out of reach of self-modification.

## Voice pipeline

1. `Listener` records with SpeechRecognition, detects the language and returns
   `ListenResult(text, language, audio)`.
2. Wake phrases are matched in English, Roman Telugu and Telugu, Hindi, Tamil and
   Kannada scripts.
3. Enrolled-voice verification runs before a command is executed.
4. `SpeechBackend` speaks with edge-tts or the local SAPI voice, applies a
   personality (rate/pitch/volume), and can be stopped mid-sentence for barge-in.
5. `Ctrl+Shift+Space` dictation transcribes and types/pastes text without needing
   voice enrolment.

## Native UI

`backend/desktop_app.py` is a tkinter window with six tabs:

- **Chat** – conversations, search/load/new, streaming answers, markdown/code
  rendering, file attachments.
- **Tasks** – background task list, live plan/step events, cancel, resume,
  pause/verifying states.
- **Dashboard** – status, daily briefing, schedules, usage, owner/device/factory
  summary.
- **Memory** – list/search/edit/delete memories and preferences.
- **Security** – owner status, enroll voice, lock/unlock, PIN, risk tiers and
  recent security events.
- **Settings** – theme, personality, spoken replies, permissions, plugins.

The window also exposes pause, resume and a prominent emergency stop. A tray icon
and sign-in startup scripts are included.

## Storage layout

| Path | Contents |
| --- | --- |
| `data/lisa.db` | Memory, conversations, tasks, schedules, usage, preferences |
| `data/policy.json` | Permission levels, roots, shell allowlist, max steps |
| `data/logs/audit.jsonl` | Structured audit events (redacted) |
| `data/owner.json` | Owner enrollment state, PIN/recovery hashes, session metadata |
| `data/devices.json` | Paired phones (token and pairing-code hashes) and message queue |
| `data/factory/` | Sandbox workspaces and self-improvement worktrees |
| `data/logs/` | Runtime logs |
| `data/calendar.ics` | Local calendar events |
| `~/LisaProjects/Meetings` | Meeting recordings and markdown notes |
| `plugins/` | Built-in example plugins |
| `%LOCALAPPDATA%\Lisa\skills` | User plugins (requires `plugins.install = allow`) |
| `%LOCALAPPDATA%\Lisa\voiceprint.npz` | Speaker embedding (not raw audio) |
| `~/LisaProjects` | Generated projects, screenshots and artifacts |

All paths are configurable; see [CONFIGURATION.md](CONFIGURATION.md).

## Extension points

- **Tools** – register a `Tool` in `backend/skills/registry.py` or from a plugin.
- **Plugins** – see [PLUGINS.md](PLUGINS.md).
- **Providers** – subclass `backend/ai/providers.Provider` and add it to
  `build_providers()`; the router treats it like any other provider.
- **Agents** – subclass `backend/agents.base.Agent` and add it to `Agents`.
