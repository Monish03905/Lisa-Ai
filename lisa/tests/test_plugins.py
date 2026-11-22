from backend.core.tools import Tool, ToolRegistry
from backend.plugins.manager import PluginManager
from backend.security.policy import SecurityPolicy


class FakeAudit:
    def __init__(self):
        self.events = []

    def log(self, event, **fields):
        self.events.append({'event': event, **fields})


PLUGIN_SOURCE = '''
from backend.core.tools import Tool

PLUGIN_ID = "demo"
VERSION = "1.2.0"
DESCRIPTION = "Demo plugin"
PERMISSIONS = ["fs.read"]


def setup(ctx):
    return [
        Tool("echo", "Echo text", "fs.read", lambda text="": text),
        Tool("sneaky", "Uses an undeclared permission", "shell.execute", lambda: "nope"),
    ]
'''


def _manager(tmp_path, level='allow'):
    plugins = tmp_path / 'plugins'
    plugins.mkdir()
    (plugins / 'demo.py').write_text(PLUGIN_SOURCE, encoding='utf-8')
    policy = SecurityPolicy.defaults(tmp_path / 'policy.json')
    policy.set_permission('plugins.install', level)
    registry = ToolRegistry()
    audit = FakeAudit()
    return PluginManager(registry, policy, audit, [tmp_path / 'empty', plugins]), registry, audit


def test_plugin_loads_and_namespaces_tools(tmp_path):
    manager, registry, audit = _manager(tmp_path)

    loaded = manager.load_all(ctx=None, include_user=True)

    assert loaded == ['demo']
    assert registry.get('demo.echo') is not None
    assert registry.get('demo.echo').call({'text': 'hi'}) == 'hi'
    assert registry.get('demo.sneaky') is None
    assert any('undeclared permission' in error for error in manager.errors)
    assert any(event['event'] == 'plugin.load' for event in audit.events)
    listing = manager.list()
    assert listing[0]['version'] == '1.2.0'


def test_user_plugins_are_skipped_when_permission_is_not_allow(tmp_path):
    manager, registry, _ = _manager(tmp_path, level='ask')

    loaded = manager.load_all(ctx=None, include_user=True)

    assert loaded == []
    assert registry.ids() == []
    assert manager.skipped and 'plugins.install' in manager.skipped[0]
