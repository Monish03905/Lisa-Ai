# Lisa security model

Lisa can open apps, type, click, read the screen, move files and run allow-listed
commands. The security layer makes those powers explicit and auditable.

## Permissions

Every tool declares a permission. The persistent policy
(`data/policy.json`) maps each permission to one of three levels:

| Level | Behaviour |
| --- | --- |
| `allow` | The tool runs without asking |
| `ask` | The user must approve each call (window dialog, or spoken confirmation) |
| `deny` | The orchestrator blocks the call and records why |

Default policy:

| Permission | Default | Covers |
| --- | --- | --- |
| `fs.read` | allow | Reading files inside read roots, searching, recent files |
| `fs.write` | ask | Writing/organising files |
| `fs.delete` | ask | Deleting files and duplicates |
| `apps.control` | allow | Opening/closing applications, plugins that declare it |
| `input.control` | ask | Keyboard and mouse automation |
| `browser.control` | allow | Opening URLs and browser automation |
| `screen.capture` | allow | Screenshots and screen reading |
| `clipboard.read` | allow | Reading the clipboard |
| `clipboard.write` | allow | Writing the clipboard |
| `system.power` | ask | Shutdown/restart |
| `system.settings` | allow | Volume and brightness |
| `communication.send` | ask | WhatsApp drafts and other outbound communication |
| `mail.read` | allow | Searching and reading the configured mailbox |
| `mail.send` | ask | Sending email through the configured SMTP account |
| `calendar.read` | allow | Listing local calendar events |
| `calendar.write` | ask | Adding local calendar events |
| `audio.record` | ask | Recording microphone audio for meeting notes |
| `shell.execute` | ask | Allow-listed shell commands |
| `image.generate` | allow | Image generation requests |
| `plugins.install` | ask | Loading user plugins from `%LOCALAPPDATA%\Lisa\skills` |
| `memory.write` | allow | Remembering and editing memories |
| `memory.delete` | ask | Deleting memories |

Change levels in **Settings → Permissions** (saved immediately) or by editing the
policy file while Lisa is stopped.

## Approval flow

1. The orchestrator asks `SecurityPolicy.level(tool.permission)`.
2. `deny` blocks immediately.
3. `ask` calls the approval handler with the tool description and arguments.
   - In the window: a confirmation dialog.
   - In voice mode: Lisa reads the action and waits for a spoken confirmation,
     matched against the enrolled voice.
4. Declined or missing approvals mark the task `blocked`; no tool runs.

The approval prompt shows the actual arguments with secrets redacted.

## Command validator

`backend/security/validator.py` rejects:

- destructive system patterns (disk format/partition, boot configuration edits,
  shadow-copy deletion, registry deletion, recursive drive deletion, filesystem
  creation, raw device writes, account creation, credential dumping);
- encoded PowerShell and remote-script pipes;
- shell chaining/redirection (`; & | ` < >` and newlines);
- executables outside the allowlist.

The allowlist lives in the policy file (default: `git`, `python`, `py`, `pytest`,
`pip`, `npm`, `node`, `npx`, `dir`, `where`, `tasklist`, `echo`, `type`).
Shell commands also require the `shell.execute` permission.

## Path restrictions

`SafeFiles` resolves every path with `Path.resolve()` and requires it to stay
inside an allowed root. Read and write roots are separate
(`LISA_READ_ROOTS`, `LISA_WRITE_ROOTS`). Sensitive locations (for example `.ssh`,
`.aws`, browser credential stores) are refused. Symlink/parent traversal cannot
escape a root because containment is checked after resolution.

## Secrets

- Keys live in `.env` or `credentials.json`, both excluded from Git.
- Logs, task output and UI output pass through `redact()`, which masks Google,
  OpenAI, Anthropic, GitHub, AWS, Slack, private-key and `api_key=...` patterns.
- Plugins receive the context but never the provider keys through tools.
- Do not commit `.env`, `credentials.json`, `contacts.json`, `data/` or the venv.

## Prompt-injection protection

Web pages, files, emails and plugin text are treated as untrusted data. Lisa
wraps untrusted text with explicit `<<<UNTRUSTED DATA>>>` markers, strips control
characters and known marker spoofing, and flags instruction-like phrases
("ignore previous instructions", "reveal your system prompt", encoded role
overrides, requests to send secrets). The planner keeps such text out of the
agent-rule section of its prompt.

## Rate limiting and retries

Local rate limiters protect AI providers and tools (120 calls/minute per AI
provider by default). Provider retries only happen for retryable errors and are
capped by `AI_MAX_RETRIES`. Tool retries are limited to a fixed set of read-only
tools and a single retry.

## Audit trail

`data/logs/audit.jsonl` records app start, plans, tool start/finish, approval
decisions, blocked steps, task runs, schedule runs and plugin loads. Arguments and
observations are truncated and redacted. The dashboard can show recent events.

## Emergency stop

The window header and the voice commands `emergency stop`, `stop everything`,
`freeze` or `abort everything` activate a global flag. Cancellation is signalled
to running tasks, further tool execution is refused, and automation calls raise
before doing anything. Say `resume` (or press Resume) to re-enable.

## Threat model and limits

- Speaker matching is a convenience filter, not authentication or anti-spoofing.
  Anyone with access to the signed-in Windows session can use the window.
- Voice recognition audio is sent to Google (and transcripts may be sent to the
  configured AI provider). Local models avoid the AI call but not speech
  recognition.
- Generated code and artifacts are never executed automatically.
- OCR and browser automation depend on optional local tools; failures are reported,
  not silently ignored.
- Keep `LHM_URL` on loopback; do not expose the hardware-monitor port.
