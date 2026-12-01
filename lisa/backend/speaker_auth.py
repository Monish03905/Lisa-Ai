"""Optional local speaker verification. Convenience filter, not cryptographic auth."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

PROFILE_DIR = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "Lisa"
PROFILE = PROFILE_DIR / "voiceprint.npz"
MODEL_DIR = PROFILE_DIR / "speaker-model"
THRESHOLD = float(os.getenv("VOICE_ID_THRESHOLD", "0.40"))
_classifier = None


def enrolled() -> bool:
    return PROFILE.is_file()


def _model():
    global _classifier
    if _classifier is None:
        from speechbrain.inference.speaker import EncoderClassifier
        from speechbrain.utils.fetching import LocalStrategy

        _classifier = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb",
            savedir=str(MODEL_DIR),
            local_strategy=LocalStrategy.COPY,
            run_opts={"device": "cpu"},
        )
    return _classifier


def _embedding(audio) -> np.ndarray:
    import torch

    samples = np.frombuffer(audio.get_raw_data(convert_rate=16000, convert_width=2), dtype=np.int16)
    if samples.size < 16000:
        raise ValueError("Please speak for at least one second.")
    signal = torch.from_numpy(samples.astype(np.float32) / 32768.0).unsqueeze(0)
    with torch.inference_mode():
        vector = _model().encode_batch(signal).squeeze().cpu().numpy().astype(np.float32)
    norm = np.linalg.norm(vector)
    if not norm:
        raise ValueError("Could not create a voice sample.")
    return vector / norm


def enroll_from_microphone(samples: int = 4, profile_path: str | Path | None = None) -> str:
    """Capture four varied utterances locally and store only the averaged embedding."""
    import speech_recognition as sr

    target = Path(profile_path) if profile_path else PROFILE
    recognizer = sr.Recognizer()
    embeddings = []
    prompts = [
        "Lisa, this is my voice enrollment.",
        "Please recognize my voice when I ask for help.",
        "I use English and Roman Telugu with Lisa.",
        "Open my project and tell me what you can do.",
    ]
    with sr.Microphone() as microphone:
        recognizer.adjust_for_ambient_noise(microphone, duration=0.8)
        for index in range(min(samples, len(prompts))):
            print(f"Enrollment sample {index + 1}/{samples}: {prompts[index]}")
            audio = recognizer.listen(microphone, timeout=15, phrase_time_limit=8)
            embeddings.append(_embedding(audio))
    profile = np.mean(np.stack(embeddings), axis=0)
    profile /= np.linalg.norm(profile)
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(target, embedding=profile, version=np.array([1]))
    return f"Local voice profile saved at {target}. This is a convenience speaker check, not secure identity proof."


def score_audio(audio, profile_path: str | Path | None = None) -> float | None:
    """Cosine similarity against a stored profile, or None when unavailable."""
    target = Path(profile_path) if profile_path else PROFILE
    if not target.is_file():
        return None
    try:
        current = _embedding(audio)
        with np.load(target, allow_pickle=False) as data:
            reference = np.asarray(data["embedding"], dtype=np.float32)
        return float(np.dot(current, reference) / (np.linalg.norm(current) * np.linalg.norm(reference)))
    except Exception as exc:
        print(f"[VOICE ID] Verification unavailable: {exc}")
        return None


def verify_audio(
    audio,
    profile_path: str | Path | None = None,
    threshold: float | None = None,
) -> tuple[bool, float | None]:
    """Return false closed when no local profile is enrolled or verification fails."""
    score = score_audio(audio, profile_path)
    if score is None:
        return False, None
    return score >= (THRESHOLD if threshold is None else threshold), score
