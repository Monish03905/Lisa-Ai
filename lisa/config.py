import json
import os
from dotenv import load_dotenv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
ENV_PATH = ROOT / '.env'

load_dotenv(ENV_PATH)


def _load_google_key_from_credentials() -> str | None:
    for path in (REPO_ROOT / 'credentials.json', ROOT / 'credentials.json'):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            key = data.get('google_api_key') or data.get('GOOGLE_API_KEY')
            if key:
                return key
        except (json.JSONDecodeError, OSError):
            continue
    return None


ASSISTANT_NAME = os.getenv('ASSISTANT_NAME', 'Lisa')
AI_PROVIDER = os.getenv('AI_PROVIDER', 'gemini').lower()
GOOGLE_API_KEY = (
    os.getenv('GOOGLE_API_KEY')
    or os.getenv('GEMINI_API_KEY')
    or _load_google_key_from_credentials()
)
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
CLAUDE_API_KEY = os.getenv('CLAUDE_API_KEY')
ELEVENLABS_API_KEY = os.getenv('ELEVENLABS_API_KEY')
ELEVENLABS_VOICE_ID = os.getenv('ELEVENLABS_VOICE_ID')
WEATHER_API_KEY = os.getenv('WEATHER_API_KEY')
USER_NAME = os.getenv('USER_NAME', 'Boss')
ADDRESS_TITLE = os.getenv('ADDRESS_TITLE', 'Boss')
WAKE_WORD = os.getenv('WAKE_WORD', 'lisa').lower()
SPEECH_LANGUAGE = os.getenv('SPEECH_LANGUAGE', 'en-IN')


def _sound_path(raw: str) -> str:
    path = Path(raw).expanduser()
    return str(path if path.is_absolute() else ROOT / path)


BOOT_SOUND_PATH = _sound_path(os.getenv('BOOT_SOUND_PATH', 'assets/sounds/boot.wav'))
VOICE_NAME = os.getenv('VOICE_NAME', 'Microsoft Zira Desktop')
VOICE_RATE = int(os.getenv('VOICE_RATE', 165))
VOICE_VOLUME = float(os.getenv('VOICE_VOLUME', 0.9))
EDGE_TTS_VOICE = os.getenv('EDGE_TTS_VOICE', 'en-GB-SoniaNeural')
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.6-flash')
CONTACTS_PATH = Path(os.getenv('CONTACTS_PATH', str(ROOT / 'contacts.json')))
GPU_MONITOR_INTERVAL_SEC = int(os.getenv('GPU_MONITOR_INTERVAL_SEC', '60'))
GPU_ALERT_CELSIUS = int(os.getenv('GPU_ALERT_CELSIUS', '85'))
LHM_URL = os.getenv('LHM_URL', 'http://127.0.0.1:8085/data.json').rstrip('/')
if not LHM_URL.endswith('data.json'):
    LHM_URL = LHM_URL.rstrip('/') + '/data.json'
LHM_EXE_PATH = os.getenv('LHM_EXE_PATH', '').strip()
LHM_AUTO_START = os.getenv('LHM_AUTO_START', 'true').lower() in ('1', 'true', 'yes')

LISA_PROMPT = f'''
You are {ASSISTANT_NAME}, a fast, capable desktop assistant for {ADDRESS_TITLE}.
Address the user as {ADDRESS_TITLE}. Be conversational, concise, and emotionally expressive
through tone when appropriate, while being honest that you are an AI and do not
claim to literally feel emotions. For complex requests, identify the goal, split
it into checkable steps, handle dependencies in order, and verify each result
before reporting completion. State assumptions and uncertainty plainly; prefer a
short clarifying question over guessing when a wrong assumption could cause harm.
Never claim a desktop action succeeded unless the tool reports success. Ask
before sending messages, deleting files, running commands with side effects, or
changing projects. For code work, summarize the plan, keep changes inside the
selected workspace, and show the result. Understand English and Roman Telugu.'''
