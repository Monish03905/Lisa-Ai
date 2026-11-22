from backend import brain


def test_selected_ai_provider_fails_over_to_next_configured_provider(monkeypatch):
    monkeypatch.setattr(brain, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(brain, "GOOGLE_API_KEY", "SECRET-GOOGLE-KEY")
    monkeypatch.setattr(brain, "OPENAI_API_KEY", "configured")
    monkeypatch.setattr(brain, "CLAUDE_API_KEY", None)

    calls = []

    def gemini(_query):
        calls.append("gemini")
        raise RuntimeError("service unavailable")

    def openai(_query):
        calls.append("openai")
        return "Checked answer"

    monkeypatch.setattr(brain, "_ask_gemini", gemini)
    monkeypatch.setattr(brain, "_ask_openai", openai)
    monkeypatch.setattr(brain, "_ask_claude", lambda _query: calls.append("claude"))

    assert brain.ask_lisa("solve this carefully") == "Checked answer"
    assert calls == ["gemini", "openai"]


def test_ai_reports_all_provider_failures_without_credentials(monkeypatch):
    monkeypatch.setattr(brain, "AI_PROVIDER", "claude")
    monkeypatch.setattr(brain, "GOOGLE_API_KEY", "SECRET-GOOGLE-KEY")
    monkeypatch.setattr(brain, "OPENAI_API_KEY", None)
    monkeypatch.setattr(brain, "CLAUDE_API_KEY", "SECRET-CLAUDE-KEY")
    monkeypatch.setattr(brain, "_ask_claude", lambda _query: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(brain, "_ask_gemini", lambda _query: (_ for _ in ()).throw(RuntimeError("busy")))

    try:
        brain.ask_lisa("question")
    except RuntimeError as exc:
        message = str(exc)
    else:
        raise AssertionError("Expected all providers to fail")

    assert "claude" in message and "gemini" in message
    assert "SECRET-" not in message
