from backend.core.planner import Planner
from backend.core.tools import Tool


class FakeAI:
    def __init__(self, reply):
        self.reply = reply
        self.prompts = []

    def ask_text(self, prompt, *, system='', task='chat', temperature=None):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def _tools():
    return [
        Tool('answer', 'Answer directly.', 'fs.read', lambda question='': 'answer'),
        Tool('get_time', 'Read the clock.', 'fs.read', lambda: '12:00'),
    ]


def test_planner_parses_fenced_json_and_drops_unknown_tools():
    reply = (
        '```json\n'
        '{"steps": [{"thought": "say hi", "tool": "answer", "args": {"question": "hi"}},'
        ' {"thought": "invented", "tool": "rm_rf", "args": {}}]}\n'
        '```'
    )
    planner = Planner(FakeAI(reply), max_steps=4)

    steps = planner.plan('say hi', _tools())

    assert steps == [{'thought': 'say hi', 'tool': 'answer', 'args': {'question': 'hi'}}]


def test_planner_falls_back_when_model_returns_garbage():
    planner = Planner(FakeAI('I cannot help with that.'), max_steps=3)

    steps = planner.plan('what time is it', _tools())

    assert steps and steps[0]['tool'] == 'answer'


def test_planner_falls_back_when_model_errors():
    planner = Planner(FakeAI(RuntimeError('offline')), max_steps=3)

    steps = planner.plan('something', _tools())

    assert steps[0]['tool'] == 'answer'


def test_planner_caps_steps_and_includes_context():
    ai = FakeAI('{"steps": [{"tool": "answer", "args": {}}, {"tool": "answer", "args": {}}, {"tool": "answer", "args": {}}]}')
    planner = Planner(ai, max_steps=2)

    steps = planner.plan('goal', _tools(), instructions='be brief', context='fact: sky is blue')

    assert len(steps) == 2
    assert 'be brief' in ai.prompts[0]
    assert 'sky is blue' in ai.prompts[0]
