# Roadmap status

This page maps the 2.0 capability review to what is implemented in this repository.
Items are only marked complete when real code, configuration and tests exist.

## P0 — core intelligence

| Capability | Status | Where |
| --- | --- | --- |
| Multi-LLM brain (Gemini, OpenAI, Claude, Ollama, LM Studio) | Done | `backend/ai/providers.py` |
| Fallback chain, routing, retries, timeouts | Done | `backend/ai/router.py` |
| Context assembly, summarisation, streaming | Done | `backend/core/services.py`, `backend/memory/engine.py` |
| Cost/token tracking | Done | `Usage`, `MemoryEngine.record_usage`, `usage_report` |
| Persistent memory with vector retrieval | Done | `backend/memory` (hybrid semantic/keyword scoring) |
| Memory edit/delete, preferences, importance | Done | Memory tab, `MemoryEngine.edit/forget` |
| Autonomous planning and decomposition | Done | `backend/core/planner.py` |
| Tool selection, checkpoints, approvals | Done | `backend/core/orchestrator.py` |
| Retries, cancellation, background tasks | Done | `backend/core/tasks.py` |
| Task history and scheduling | Done | `backend/core/scheduler.py`, Tasks tab |
| Mouse/keyboard/window/screenshot/OCR | Done | `backend/automation` |
| Browser control | Done when Playwright is installed | `backend/automation/browser.py` |
| File explorer and clipboard intelligence | Done | `SafeFiles`, clipboard tools |
| Verification of actions | Done | Tool results recorded per step; the model may only summarise verified results |
| Continuous wake word | Done | `backend/assistant.py`, `backend/voice/wake.py` |
| English, Telugu, Hindi, Tamil, Kannada, Roman Telugu | Done | `backend/voice/language.py`, `backend/skills/language.py` |
| TTS personalities, rate/pitch, interruptible speech | Done | `backend/voice/tts.py` |
| Offline speech | Done for TTS; recognition is online unless Whisper is installed | `VOICE_ENGINE`, `transcribe_wav` |

## P1 — practical assistant

| Capability | Status | Notes |
| --- | --- | --- |
| Browser agent | Done | Uses Playwright when available, HTTP fetch otherwise |
| File manager | Done | List/search/read/write/organise/duplicates inside allowed roots |
| Email | Done | IMAP read/search, SMTP send; requires user configuration |
| Calendar | Done | Local iCalendar file, natural-language start times |
| WhatsApp | Done | Opens a Web draft; the user sends it |
| Coding agent | Done | Search, help, review over workspace folders |
| Terminal assistant | Done | Validated, allow-listed shell commands |
| Document assistant | Done | PDF, DOCX, XLSX, PPTX, text reading and summaries |
| Research agent | Done | Search, page extraction, cited synthesis |
| Meeting notes | Done | Records, transcribes, summarises and saves markdown |
| Clipboard/screenshot intelligence | Done | Read, explain, OCR and screen questions |
| Smart personal assistant | Done | Memory, preferences, reminders, briefings, scheduling |
| File intelligence | Done | Safe file operations plus document summaries |

## P2 — advanced intelligence

| Capability | Status | Notes |
| --- | --- | --- |
| Vision intelligence | Done | Screenshot plus vision-capable model routing |
| Proactive intelligence | Partial | Scheduled reminders, daily briefing and GPU alerts are real; Lisa does not invent unprompted suggestions |
| Plugin/skill architecture | Done | Id, description, permissions, schema, handler, docs and tests |
| Multi-agent collaboration | Done | Agents share the tool registry and can be orchestrated together; no peer-to-peer agent chat |

## P3 — user experience

| Capability | Status |
| --- | --- |
| Native UI with voice visualizer | Done |
| Streaming responses | Done |
| Conversation history and search | Done |
| File attachments | Done |
| Code and markdown rendering | Done |
| Themes and personality controls | Done |
| Dashboard (status, tasks, schedules, usage) | Done |
| Emergency stop and pause controls | Done |

## P4 — security and reliability

| Capability | Status | Where |
| --- | --- | --- |
| Permission manager | Done | `backend/security/policy.py` |
| Command validator and dangerous-command blocker | Done | `backend/security/validator.py` |
| Approval flow | Done | Orchestrator + window/voice approval |
| Audit logging | Done | `data/logs/audit.jsonl` |
| Secret manager and redaction | Done | `backend/security/secrets.py`, `.env` |
| Path restrictions | Done | `backend/security/paths.py` |
| Rate limiting | Done | `backend/security/rate_limit.py` |
| Prompt-injection protection | Done | `sanitize_untrusted`, `find_prompt_injection` |
| Emergency stop | Done | `backend/security/emergency.py` |

## 2.1 — autonomy, security and devices

| Capability | Status | Where |
| --- | --- | --- |
| Owner voice identity (multi-sample enrollment, threshold, unknown-speaker rejection) | Done | `backend/security/owner.py` |
| Replay detection, failed-attempt lock, sessions with expiry | Done | `backend/security/owner.py` |
| PIN and recovery-code fallback | Done | `backend/security/owner.py`, `commands.py` |
| Central authorization gateway with LOW/MEDIUM/HIGH risk tiers | Done | `backend/security/gateway.py` |
| High-risk actions require owner session even from typed chat | Done | Gateway used by commands and orchestrator |
| Persistent task engine (states, timeout, resume after restart, verification event) | Done | `backend/core/tasks.py`, `orchestrator.py` |
| Local STT option (Vosk) and VAD energy gate | Done | `backend/voice/listener.py`, `backend/voice/local_stt.py` |
| Mic diagnostics command with latency | Done | `mic check` |
| Memory backup, restore with safety copy, expiry, correction, document ingestion | Done | `backend/memory`, `commands.py` |
| Sandbox project workspaces (copy, diff, test, rollback, discard) | Done | `backend/factory/workspace.py` |
| Self-improvement git worktrees with security-file guard | Done | `backend/factory/self_improve.py` |
| Specialist agents (planner, debugger, tester, security reviewer, docs, windows, supervisor) | Done | `backend/agents/specialists.py` |
| Phone companion hub (pairing, bearer tokens, offline queue) | Done (server) | `backend/devices/hub.py` |
| Android companion source (Kotlin/Compose) | Source only, not built | `android/LisaCompanion` |
| Six-tab UI with Security tab and live owner/device/factory state | Done | `backend/desktop_app.py` |

## Distribution

- CI runs the test suite on Windows with Python 3.11 (`.github/workflows/ci.yml`).
- Source releases are published from Git tags; the repository is the deployment source.
- `install.cmd`, `start.cmd`, `startup.cmd` and `uninstall-startup.cmd` cover setup and sign-in startup.

## Known limits

- Recognition is online unless Whisper is installed; speaker matching is not
  anti-spoofing.
- Email, Playwright and Tesseract require local configuration/installation.
- Voice requests do not include a full offline wake-word model; wake detection
  runs on recognised text.
- Multi-agent collaboration is orchestration over shared tools, not independent
  agents messaging each other.
