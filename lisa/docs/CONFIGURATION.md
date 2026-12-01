# Configuration

Copy `.env.example` to `.env` (the installer does this). Values are read once at
startup; restart Lisa after editing. Never commit `.env`.

## Identity and speech input

| Variable | Default | Purpose |
| --- | --- | --- |
| `ASSISTANT_NAME` | `Lisa` | Name used in prompts and greetings |
| `USER_NAME` | `Boss` | Used in short replies |
| `ADDRESS_TITLE` | `Boss` | How Lisa addresses you |
| `WAKE_WORD` | `lisa` | Extra wake word (the common Lisa phrases are always accepted) |
| `SPEECH_LANGUAGE` | `en-IN` | Default recognition language |
| `SPEECH_LANGUAGES` | `en-IN,te-IN` | Languages offered to the recogniser |
| `LANGUAGE_AUTO` | `true` | Detect the spoken language automatically |
| `VOICE_ID_THRESHOLD` | `0.40` | Speaker-match threshold |
| `OWNER_SESSION_MINUTES` | `15` | Owner session lifetime after a verified match |
| `OWNER_MAX_FAILURES` | `5` | Failed verifications before the owner is locked |
| `OWNER_LOCK_MINUTES` | `5` | Lock duration |
| `OWNER_REPLAY_WINDOW_SEC` | `120` | Replayed-audio fingerprint window |
| `STT_ENGINE` | `auto` | `auto`, `google` or `local` (Vosk) |
| `VOSK_MODEL_PATH` | – | Local Vosk model folder for offline recognition |

## AI providers

| Variable | Default | Purpose |
| --- | --- | --- |
| `AI_PROVIDER` | `gemini` | Preferred provider (`gemini`, `openai`, `claude`, `ollama`, `lmstudio`) |
| `AI_ORDER` | `gemini,openai,claude,ollama,lmstudio` | Fallback order |
| `AI_PREFER_LOCAL` | `false` | Try Ollama/LM Studio first |
| `GOOGLE_API_KEY` / `GEMINI_API_KEY` | – | Gemini key (also read from `credentials.json`) |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Gemini chat model |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | –, `gpt-4o-mini` | OpenAI |
| `CLAUDE_API_KEY`, `CLAUDE_MODEL` | –, `claude-sonnet-4-20250514` | Anthropic |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | `http://127.0.0.1:11434/v1`, `llama3.2` | Local Ollama |
| `LMSTUDIO_BASE_URL`, `LMSTUDIO_MODEL` | `http://127.0.0.1:1234/v1`, `local-model` | LM Studio |
| `AI_TIMEOUT_SEC` | `45` | HTTP timeout per request |
| `AI_MAX_RETRIES` | `2` | Retries for retryable provider errors |
| `AI_STREAMING` | `true` | Stream tokens to the window |
| `AI_MAX_OUTPUT_TOKENS` | `900` | Base output cap (task profiles may raise it) |
| `EMBEDDING_PROVIDER` | `auto` | `auto`, `gemini`, `openai` or local fallback |
| `GEMINI_EMBEDDING_MODEL` | `text-embedding-004` | Gemini embeddings |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI embeddings |

## Memory, storage and automation

| Variable | Default | Purpose |
| --- | --- | --- |
| `LISA_DATA_DIR` | `lisa/data` | Base data directory |
| `LISA_LOG_DIR` | `<data>/logs` | Logs and `audit.jsonl` |
| `LISA_MEMORY_DB` | `<data>/lisa.db` | SQLite database |
| `LISA_OWNER_STATE` | `<data>/owner.json` | Owner enrollment, PIN/recovery hashes, session state |
| `LISA_OWNER_VOICEPRINT` | `%LOCALAPPDATA%\Lisaoiceprint.npz` | Speaker embedding file |
| `LISA_DEVICE_STATE` | `<data>/devices.json` | Paired devices and queued messages |
| `LISA_FACTORY_DIR` | `<data>/factory` | Sandbox workspaces and self-improvement worktrees |
| `FACTORY_TIMEOUT_SEC` | `600` | Sandbox/test command timeout |
| `TASK_TIMEOUT_SEC` | `900` | Deadline for a planned task |
| `LISA_POLICY_PATH` | `<data>/policy.json` | Permission policy |
| `LISA_PLUGINS_DIR` | `lisa/plugins` | Built-in plugins |
| `LISA_PROJECTS_HOME` | `~/LisaProjects` | Generated projects and artifacts |
| `LISA_WORKSPACE_ROOTS` | projects, Documents, Desktop | Default workspace roots |
| `LISA_READ_ROOTS` | workspace roots | Allowed read roots |
| `LISA_WRITE_ROOTS` | projects, data | Allowed write roots |
| `LISA_SCREENSHOT_DIR` | `~/LisaProjects/Screenshots` | Screenshot output |
| `MEMORY_CONTEXT_LIMIT` | `6` | Memories injected into prompts |
| `MEMORY_HISTORY_LIMIT` | `12` | Messages kept in the prompt |
| `MEMORY_SUMMARIZE_AFTER` | `24` | Messages before summarisation |
| `AGENT_MAX_STEPS` | `10` | Maximum orchestrator steps per task |
| `SCHEDULER_ENABLED` | `true` | Run reminders/schedules |
| `SCHEDULER_INTERVAL_SEC` | `20` | Scheduler poll interval |
| `DAILY_BRIEFING_ENABLED` | `true` | Schedule the morning briefing |
| `DAILY_BRIEFING_TIME` | `08:30` | Briefing time |
| `CONTACTS_PATH` | `lisa/contacts.json` | WhatsApp contacts |
| `GPU_MONITOR_INTERVAL_SEC` | `60` | GPU alert interval (0 disables) |
| `GPU_ALERT_CELSIUS` | `85` | GPU alert threshold |

## Phone companion hub

| Variable | Default | Purpose |
| --- | --- | --- |
| `DEVICE_HUB_ENABLED` | `true` | Start the hub with the assistant |
| `DEVICE_HUB_HOST` | `127.0.0.1` | Bind address (loopback recommended) |
| `DEVICE_HUB_PORT` | `8765` | Port |
| `LISA_DEVICE_STATE` | `<data>/devices.json` | Pairing state persistence |

The Android companion (`android/LisaCompanion`) receives the pairing link
`lisa://pair?host=...&port=...&code=...`, registers once and then long-polls for
messages. It has not been built or run as part of this repository; treat it as
source that needs to be compiled in Android Studio.

## Voice output

| Variable | Default | Purpose |
| --- | --- | --- |
| `VOICE_ENGINE` | `auto` | `auto` (local English, edge-tts for Indian languages), `edge`, or `local` |
| `VOICE_PERSONALITY` | `calm` | `calm`, `friendly`, `energetic`, `professional`, `news` |
| `VOICE_PITCH` | `+0Hz` | Local SAPI pitch |
| `VOICE_RATE` | `165` | Local SAPI rate |
| `VOICE_VOLUME` | `0.9` | Local SAPI volume |
| `VOICE_NAME` | `Microsoft Zira Desktop` | Local SAPI voice |
| `EDGE_TTS_VOICE` | `en-GB-SoniaNeural` | Default edge voice |
| `EDGE_TTS_VOICE_EN/TE/HI/TA/KN` | see `.env.example` | Per-language edge voices |
| `BOOT_SOUND_PATH` | `assets/sounds/boot.wav` | Startup sound |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | – | Optional ElevenLabs voice |

## Email, calendar and meetings

| Variable | Default | Purpose |
| --- | --- | --- |
| `MAIL_IMAP_HOST` | – | IMAP server, e.g. `imap.gmail.com` |
| `MAIL_IMAP_PORT` | `993` | IMAP port |
| `MAIL_IMAP_SSL` | `true` | Use IMAP over TLS |
| `MAIL_IMAP_FOLDER` | `INBOX` | Mailbox folder |
| `MAIL_SMTP_HOST` | – | SMTP server, e.g. `smtp.gmail.com` |
| `MAIL_SMTP_PORT` | `587` | SMTP port (465 uses implicit TLS) |
| `MAIL_SMTP_TLS` | `true` | STARTTLS for port 587 |
| `MAIL_USERNAME` | – | Login name |
| `MAIL_PASSWORD` | – | App password (never the account password if 2FA is on) |
| `MAIL_FROM` | username | Sender address |
| `MAIL_MAX_FETCH` | `10` | Messages listed per search |
| `LISA_CALENDAR_PATH` | `<data>/calendar.ics` | Local iCalendar file |
| `LISA_MEETINGS_DIR` | `~/LisaProjects/Meetings` | Meeting WAV and markdown notes |

Use an app password, keep `.env` out of Git, and review the approval prompt before
sending mail. Sending requires `mail.send` approval (default `ask`); recording
requires `audio.record` (default `ask`).

## Hardware monitoring

| Variable | Default | Purpose |
| --- | --- | --- |
| `LHM_URL` | `http://127.0.0.1:8085/data.json` | LibreHardwareMonitor endpoint |
| `LHM_AUTO_START` | `true` | Start LHM if configured |
| `LHM_EXE_PATH` | – | Path to `LibreHardwareMonitor.exe` |

## Optional tools

- **Playwright** – `pip install playwright && playwright install chromium` for the
  browser agent and page extraction.
- **Tesseract** – install Tesseract OCR and `pytesseract` (already in
  `requirements.txt`) for `ocr_screen`.
- **LibreHardwareMonitor** – for CPU/GPU temperatures; NVIDIA falls back to
  `nvidia-smi`.
- **Whisper** (`openai-whisper`) – optional higher-quality dictation transcription;
  otherwise Google recognition is used.
