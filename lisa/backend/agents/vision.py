"""Vision agent: screenshot understanding with OCR fallback."""

from __future__ import annotations

from backend.agents.base import Agent
from backend.ai.types import ChatMessage


class VisionAgent(Agent):
    name = 'vision'
    label = 'Vision agent'
    tool_ids = ['screenshot', 'read_screen', 'ocr_screen', 'clipboard_get']

    def instructions(self) -> str:
        return 'Describe screenshots accurately and point out actionable details. Do not guess about hidden content.'

    def run(self, task: str = '', conversation_id: str | None = None, require_approval=None, max_steps: int | None = None) -> str:
        question = str(task or '').strip() or 'Describe what is on the screen and point out anything important.'
        from backend.automation.screenshot import capture_for_model

        path = capture_for_model()
        try:
            result = self.services.ai.ask(
                [ChatMessage('user', question, images=[str(path)])],
                system='You are Lisa looking at the user screen. Answer the question using only what is visible.',
                task='vision',
                temperature=0.2,
            )
            return f'{result.text}\n\n(Screenshot: {path})'
        except Exception as exc:
            return self._ocr_fallback(path, question, exc)

    def _ocr_fallback(self, path, question: str, error: Exception) -> str:
        from backend.automation import ocr

        ok, reason = ocr.available()
        if not ok:
            return (
                f'Vision analysis is unavailable ({error}) and OCR is not installed ({reason}). '
                f'The screenshot is saved at {path}.'
            )
        text = ocr.extract_text(path)
        if not text.strip():
            return f'Vision analysis is unavailable ({error}) and no text was found in the screenshot ({path}).'
        summary = self.services.ai.ask_text(
            f'Screen text from OCR:\n{text[:6000]}\n\nQuestion: {question}',
            system='You are Lisa. Answer using the OCR text only; mention that this came from OCR.',
            task='summary',
        )
        return f'{summary}\n\n(OCR from {path})'
