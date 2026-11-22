# Lisa desktop assistant

Lisa is an open-source Windows desktop assistant with a native chat window, wake-word voice commands, optional local speaker matching, global dictation, and local artifact output. It is designed to address the owner as **Boss**. It can use Gemini or the configured OpenAI/Claude provider for generated answers and artifacts.

## Install and run (Command Prompt)

1. Run `lisa\install.cmd`.
2. Edit `lisa\.env`: set `GOOGLE_API_KEY` and `USER_NAME` if desired. `ADDRESS_TITLE=Boss` keeps the requested form of address. LibreHardwareMonitor settings are in the same file.
3. Run `lisa\enroll-voice.cmd` in a quiet room and speak the four displayed prompts.
4. Run `lisa\start.cmd`. The native Lisa window and always-listening assistant start together.

To start Lisa at Windows sign-in, run `lisa\startup.cmd` once; the window starts minimized. Remove that scheduled task with `lisa\uninstall-startup.cmd`.

## Voice and desktop features

- **“Hey Lisa, open YouTube”** and supported Windows applications or website URLs.
- **“Open project MyProject”** opens an existing folder. **“Create project MyApp for a …”** creates AI-generated starter files under `%USERPROFILE%\LisaProjects`; Lisa validates paths and does not run generated code.
- **“WhatsApp Alex saying …”** opens a WhatsApp Web draft; review and send it in WhatsApp.
- **“Check disk space”**, **“GPU temperature”**, and **“CPU temperature”**. GPU/CPU sensors use LibreHardwareMonitor; NVIDIA can fall back to `nvidia-smi`.
- **“Generate image …”** uses Gemini image generation. **“Create presentation about …”** creates a PowerPoint file. **“Design a 3D model of …”** creates a primitive GLB blockout, not a finished sculpt.
- Press **Ctrl+Shift+Space**, speak, and Lisa pastes the transcript into the focused Windows app (WisprFlow-style push-to-dictate). Dictation works before voice enrollment.
- English and common Roman Telugu command phrases are normalized before routing. Speech recognition is configured for `en-IN`; transcription quality depends on the microphone and Google recognition.

## Speaker verification and privacy

Lisa records four enrollment utterances, computes a local speaker embedding, and stores only that embedding under `%LOCALAPPDATA%\Lisa\voiceprint.npz`. It does **not** save the raw enrollment recordings. A local SpeechBrain model checks spoken commands against the enrolled profile and rejects commands when the profile/model is unavailable. Until you enroll, wake-word commands stay locked while dictation and the typed window remain available.

Speaker matching is a convenience filter, not secure authentication or anti-spoofing. Anyone who can access the signed-in Windows session may use the typed interface. Do not use voice matching alone to authorize financial or other sensitive actions. Lisa's current Google speech-recognition call sends command audio to Google's service; speaker matching happens after transcription. AI answers and artifact generation send prompts to the configured provider.

Lisa can use a warm, humorous, or empathetic tone; it does not literally experience emotions. AI answers may be wrong, so verify factual claims and generated files before relying on them.

## Requirements and limitations

- Windows 10/11, Python 3.11, microphone, speakers, and internet for Google speech recognition / configured AI services.
- Gemini API access is required for AI answers, project scaffolding, generated images, presentations, and 3D blockouts. Provider availability, usage limits, and charges depend on your account.
- LibreHardwareMonitor must have its Remote Web Server enabled for its sensors. Keep the listener's port on loopback (`127.0.0.1`).
- `LisaProjects\Generated` contains generated media. Project scaffolds are written to `LisaProjects\<name>` and never auto-executed.

## Development checks

```cmd
cd lisa
.venv-runtime\Scripts\python.exe -m pytest tests -q
```

MIT License: see [LICENSE](LICENSE).
