from backend.commands import process_command


class StubMemory:
    def __init__(self):
        self.items = []
        self.deleted = []
        self.purged = 0
        self.restored = []

    def remember(self, content, *, kind='fact', importance=0.5, **kwargs):
        record = {'id': len(self.items) + 1, 'content': content, 'kind': kind}
        self.items.append(record)
        return {**record, 'message': f'Remembered: {content}', 'updated': False}

    def search(self, query, limit=5):
        return [item for item in self.items if query.lower() in item['content'].lower()][:limit]

    def list_memories(self, limit=100):
        return self.items[:limit]

    def forget(self, identifier):
        self.deleted.append(identifier)
        return {'deleted': True, 'message': f'Forgot memory #{identifier}'}

    def correct(self, memory_id, content):
        for item in self.items:
            if item['id'] == memory_id:
                item['content'] = content
                return item
        return None

    def expire(self):
        self.purged += 1
        return self.purged

    def backup(self):
        return 'C:/data/backups/memory-test.db'

    def restore(self, path):
        self.restored.append(path)
        return 'C:/data/memory.db.pre-restore'


class StubFiles:
    def __init__(self, text=''):
        self.text = text

    def read_document(self, path, max_chars=20000):
        return {'path': path, 'text': self.text, 'note': 'Read as UTF-8 text.', 'chars': len(self.text)}


class StubScheduler:
    def __init__(self):
        self.added = []
        self.cancelled = []

    def add(self, prompt, when, *, kind=None):
        self.added.append({'prompt': prompt, 'when': when, 'kind': kind})
        return len(self.added)

    def cancel(self, schedule_id):
        self.cancelled.append(schedule_id)
        return True


class StubTasks:
    def __init__(self):
        self.cancelled = []

    def cancel(self, task_id):
        self.cancelled.append(task_id)
        return True


class StubPolicy:
    def __init__(self):
        self.deleting_allowed = False
        self.approvals = {}

    def allows(self, permission):
        return permission == 'memory.delete' and self.deleting_allowed

    def denied(self, permission):
        return False

    def needs_approval(self, permission):
        return bool(self.approvals.get(permission, False))


class StubPlugins:
    def describe(self):
        return '- demo v1.0.0'


class StubTools:
    def get(self, tool_id):
        return None


class StubFactory:
    def __init__(self):
        self.created = []
        self.ran = []
        self.rolled_back = []
        self.discarded = []

    def create(self, source, label=''):
        self.created.append(source)
        return {'id': 'ws-1', 'source': source, 'label': label or 'demo', 'files': 3}

    def list(self):
        return [{'id': 'ws-1', 'label': 'demo', 'files': 3}]

    def changed(self, workspace_id):
        return ['changed: src/app.py'] if workspace_id == 'ws-1' else []

    def run(self, workspace_id, argv):
        self.ran.append((workspace_id, argv))
        return {'exit_code': 0, 'stdout': '3 passed', 'stderr': '', 'timed_out': False}

    def rollback(self, workspace_id):
        self.rolled_back.append(workspace_id)
        return 2

    def discard(self, workspace_id):
        self.discarded.append(workspace_id)


class StubImprove:
    def __init__(self):
        self.started = []
        self.commits = []
        self.discarded = []

    def start(self, repo, label=''):
        self.started.append(repo)
        return {'id': 'self-1', 'branch': 'lisa/self-1', 'repo': repo}

    def list(self):
        return [{'id': 'self-1', 'branch': 'lisa/self-1'}]

    def diff(self, workspace_id):
        return ' app.py | 2 +-\n'

    def run(self, workspace_id, argv):
        return {'exit_code': 0, 'stdout': '2 passed', 'stderr': '', 'timed_out': False}

    def commit(self, workspace_id, message):
        self.commits.append((workspace_id, message))
        return {'sha': 'abc123', 'files': ['app.py']}

    def rollback(self, workspace_id):
        return f'Branch {workspace_id} reset.'

    def discard(self, workspace_id):
        self.discarded.append(workspace_id)
        return f'Discarded {workspace_id}.'


class StubServices:
    def __init__(self):
        self.memory = StubMemory()
        self.files = StubFiles()
        self.factory = StubFactory()
        self.improve = StubImprove()
        self.scheduler = StubScheduler()
        self.tasks = StubTasks()
        self.policy = StubPolicy()
        self.plugins = StubPlugins()
        self.tools = StubTools()
        self.stopped = 0
        self.resumed = 0
        self.submitted = []

    def stop_everything(self, reason=''):
        self.stopped += 1

    def resume(self):
        self.resumed += 1

    def submit_task(self, goal):
        self.submitted.append(goal)
        return len(self.submitted)

    def schedule_rows(self):
        return [{'id': 1, 'when': '2026-01-02 08:00', 'prompt': 'stretch', 'status': 'pending'}]

    def task_rows(self):
        return [{'id': 7, 'status': 'running', 'goal': 'build report'}]

    def status(self):
        return {
            'providers': [{'id': 'gemini', 'available': True}, {'id': 'ollama', 'available': False}],
            'memories': len(self.memory.items),
            'tasks_running': 1,
            'schedules_pending': 1,
            'emergency': {'active': False},
        }

    def daily_briefing(self):
        return 'Good morning.'

    def run_task(self, task):
        return f'Ran: {task}'

    def chat(self, command, stream_cb=None):
        return f'AI reply to: {command}'

    def mic_diagnostics(self):
        return {
            'ok': True,
            'devices': ['Microphone (Realtek)'],
            'engine': 'google',
            'energy_threshold': 300.0,
            'last_latency_ms': 420.0,
        }


def test_remember_recall_and_delete_confirmation():
    services = StubServices()

    result = process_command('remember that I prefer dark tea', services=services)
    assert result['action'] == 'memory'
    assert 'dark tea' in result['response']
    assert services.memory.items[0]['content'] == 'I prefer dark tea'

    recalled = process_command('what do you remember about tea', services=services)
    assert 'dark tea' in recalled['response']

    blocked = process_command('forget memory 1', services=services)
    assert blocked['action'] == 'confirmation_required'
    assert services.memory.deleted == []

    confirmed = process_command('forget memory 1', services=services, confirm_destructive=True)
    assert confirmed['action'] == 'memory'
    assert services.memory.deleted == [1]


def test_memory_maintenance_commands():
    services = StubServices()
    process_command('remember that I like sunrise runs', services=services)

    corrected = process_command('correct memory 1 to I like sunset runs', services=services)
    assert corrected['action'] == 'memory'
    assert services.memory.items[0]['content'] == 'I like sunset runs'

    missing = process_command('correct memory 99 to nothing', services=services)
    assert 'No memory with id 99' in missing['response']

    expired = process_command('clean expired memories', services=services)
    assert expired['action'] == 'memory'
    assert services.memory.purged == 1

    backup = process_command('back up memory', services=services)
    assert 'memory-test.db' in backup['response']

    gated = process_command('restore memories from C:/tmp/backup.db', services=services)
    assert gated['action'] == 'confirmation_required'
    assert services.memory.restored == []

    restored = process_command('restore memories from C:/tmp/backup.db', services=services, confirm_destructive=True)
    assert restored['action'] == 'memory'
    assert services.memory.restored == ['C:/tmp/backup.db']
    assert 'pre-restore' in restored['response']


def test_learn_from_document_stores_chunks():
    services = StubServices()
    services.files = StubFiles('Launch plan paragraph one.\n\nBudget notes paragraph two.')

    result = process_command('learn from C:/docs/plan.md', services=services)
    assert result['action'] == 'memory'
    assert 'plan.md' in result['response']
    assert services.memory.items
    assert all(item['kind'] == 'note' for item in services.memory.items)


def test_remember_with_expiry():
    services = StubServices()
    result = process_command('remember for 3 days that the wifi password rotates', services=services)
    assert result['action'] == 'memory'
    assert 'expires in 3 day' in result['response']
    assert services.memory.items[0]['content'] == 'the wifi password rotates'


def test_sandbox_commands():
    services = StubServices()

    created = process_command('sandbox C:/projects/demo', services=services)
    assert created['action'] == 'factory'
    assert 'ws-1' in created['response']
    assert services.factory.created == ['C:/projects/demo']

    listed = process_command('list sandboxes', services=services)
    assert 'ws-1' in listed['response']

    diff = process_command('sandbox diff ws-1', services=services)
    assert 'src/app.py' in diff['response']

    run = process_command('run in sandbox ws-1: python -m pytest -q', services=services)
    assert run['action'] == 'factory'
    assert services.factory.ran == [('ws-1', ['python', '-m', 'pytest', '-q'])]

    blocked = process_command('discard sandbox ws-1', services=services)
    assert blocked['action'] == 'confirmation_required'
    confirmed = process_command('discard sandbox ws-1', services=services, confirm_destructive=True)
    assert confirmed['action'] == 'factory'
    assert services.factory.discarded == ['ws-1']

    rolled = process_command('rollback sandbox ws-1', services=services)
    assert 'restored' in rolled['response']


def test_self_improvement_commands():
    services = StubServices()

    started = process_command('self-improve C:/projects/demo', services=services)
    assert started['action'] == 'self_improve'
    assert 'lisa/self-1' in started['response']
    assert services.improve.started == ['C:/projects/demo']

    listed = process_command('self status', services=services)
    assert 'self-1' in listed['response']

    diff = process_command('self diff self-1', services=services)
    assert 'app.py' in diff['response']

    tested = process_command('self test self-1: python -m pytest -q', services=services)
    assert 'exited with code 0' in tested['response']

    committed = process_command('self commit self-1: tighten gateway', services=services)
    assert 'abc123' in committed['response']
    assert services.improve.commits == [('self-1', 'tighten gateway')]

    gated = process_command('self discard self-1', services=services)
    assert gated['action'] == 'confirmation_required'
    discarded = process_command('self discard self-1', services=services, confirm_destructive=True)
    assert discarded['action'] == 'self_improve'
    assert services.improve.discarded == ['self-1']


def test_mic_diagnostics_command():
    services = StubServices()
    result = process_command('mic check', services=services)
    assert result['action'] == 'voice'
    assert 'Realtek' in result['response']
    assert '420' in result['response']


def test_reminder_add_list_and_cancel():
    services = StubServices()

    created = process_command('remind me to stretch at 18:30', services=services)
    assert created['action'] == 'schedule'
    assert services.scheduler.added == [{'prompt': 'stretch', 'when': '18:30', 'kind': None}]

    daily = process_command('remind me daily at 08:00 to stretch', services=services)
    assert daily['action'] == 'schedule'
    assert services.scheduler.added[-1]['kind'] == 'daily'

    listed = process_command('list reminders', services=services)
    assert 'stretch' in listed['response']

    cancelled = process_command('cancel reminder 1', services=services)
    assert 'Cancelled schedule #1' in cancelled['response']
    assert services.scheduler.cancelled == [1]


def test_background_tasks_and_status_and_emergency():
    services = StubServices()

    started = process_command('start a background task to build the report', services=services)
    assert started['action'] == 'task_submitted'
    assert services.submitted == ['build the report']

    listed = process_command('show tasks', services=services)
    assert '#7' in listed['response'] and 'running' in listed['response']

    cancelled = process_command('cancel task 7', services=services)
    assert services.tasks.cancelled == [7]

    status = process_command('status', services=services)
    assert status['action'] == 'status'
    assert 'gemini' in status['response']
    assert 'ollama' not in status['response']

    stop = process_command('emergency stop', services=services)
    assert stop['action'] == 'emergency_stop'
    resume = process_command('resume', services=services)
    assert resume['action'] == 'resume'
    assert services.stopped == 1 and services.resumed == 1


def test_email_calendar_and_meeting_commands(monkeypatch, tmp_path):
    services = StubServices()

    monkeypatch.setattr(
        'backend.automation.mail.search_messages',
        lambda query, limit=10: [
            {'uid': '1', 'from': 'alice@example.com', 'subject': 'Project update', 'date': '2026-01-01 09:00', 'snippet': 'ready'}
        ],
    )
    inbox = process_command('check my email', services=services)
    assert inbox['action'] == 'mail'
    assert 'Project update' in inbox['response']

    sends = []

    def fake_send(to, subject, body):
        sends.append((to, subject, body))
        return f'Email sent to {to}'

    monkeypatch.setattr('backend.automation.mail.send_message', fake_send)
    services.policy.approvals['mail.send'] = True
    gated = process_command('send email to bob@example.com subject Status body All good', services=services)
    assert gated['action'] == 'confirmation_required'
    sent = process_command(
        'send email to bob@example.com subject Status body All good',
        services=services,
        confirm_destructive=True,
    )
    assert sent['action'] == 'mail_sent'
    assert sends == [('bob@example.com', 'Status', 'All good')]

    monkeypatch.setattr('backend.automation.calendar_store.CALENDAR_PATH', tmp_path / 'calendar.ics')
    added = process_command('add calendar event Dentist at tomorrow 09:00', services=services)
    assert added['action'] == 'calendar'
    listed = process_command('what is on my calendar', services=services)
    assert 'Dentist' in listed['response']

    monkeypatch.setattr(
        'backend.automation.meetings.take_notes',
        lambda context, seconds: {'notes_path': str(tmp_path / 'notes.md'), 'summary': 'Ship on Friday.'},
    )
    services.policy.approvals['audio.record'] = True
    meeting_gate = process_command('take meeting notes for 2 minutes', services=services)
    assert meeting_gate['action'] == 'confirmation_required'
    meeting = process_command('take meeting notes for 2 minutes', services=services, confirm_destructive=True)
    assert meeting['action'] == 'meeting_notes'
    assert 'Ship on Friday.' in meeting['response']


def test_unmatched_command_uses_services_chat():
    services = StubServices()

    result = process_command('tell me a short joke', services=services)

    assert result['action'] == 'ai'
    assert result['response'].startswith('AI reply to:')
