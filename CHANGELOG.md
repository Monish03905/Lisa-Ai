# Changelog

## 2.0.0 — 2026-11-22

### Added

- Multi-provider AI router with fallback, retries, streaming, task profiles and
  token/cost tracking (Gemini, OpenAI, Anthropic, Ollama, LM Studio).
- SQLite memory engine with hybrid retrieval, de-duplication, editing, preferences,
  conversation summaries and usage accounting.
- Planner + orchestrator with permission checks, approvals, per-step persistence,
  retries, cancellation, background tasks and scheduling.
- Six agents: system, research, coding, vision, browser and memory.
- Desktop automation: input, windows, screenshots, OCR, clipboard, browser control
  and safe file operations (list/search/read/write/organise/duplicates).
- Email over IMAP/SMTP, a local iCalendar store, and meeting recording with
  transcription and markdown notes.
- Voice engine with continuous wake word, Indian language detection, Roman Telugu
  normalisation, optional speaker matching, interruptible TTS and five personalities.
- Native tkinter UI with chat streaming/markdown, tasks, dashboard, memory and
  settings tabs, themes, voice visualizer, pause and emergency stop.
- Security layer: permission policy, command validator, path restrictions, secret
  redaction, rate limiting, prompt-injection guards, audit log and emergency stop.
- Plugin system with declared permissions, namespacing, docs and example plugin.
- 86 tests and a Windows CI workflow.

### Changed

- Typed commands now preserve the speaker's casing when no translation is needed.
- Assistant-context commands are matched before generic website parsing so phrases
  such as "start a background task to ..." are routed correctly.
- Input normalisation preserves `@` so email addresses survive command parsing.

### Fixed

- Legacy compatibility for `speak_text`, `stop_speaking`, `play_boot_sound` and
  `transcribe_audio` after the voice package became a module.
- Status/dashboard requests no longer fall through to the legacy system handler.

## 1.0.0

- Initial desktop assistant: chat window, wake word, dictation, apps, sites,
  hardware reports, WhatsApp drafts, artifacts and voice enrolment.
