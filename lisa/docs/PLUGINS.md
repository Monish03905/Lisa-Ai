# Lisa plugins and skills

A plugin is a single Python file that registers one or more tools. Built-in
plugins live in `lisa/plugins`. User plugins live in
`%LOCALAPPDATA%\Lisa\skills` and only load when `plugins.install` is `allow`
(Settings → Permissions).

## Contract

Every plugin module must provide:

| Name | Required | Meaning |
| --- | --- | --- |
| `setup(ctx)` | yes | Returns a list of `Tool` objects (or `{"tools": [...]}`) |
| `PLUGIN_ID` | recommended | Namespace prefix; defaults to the filename |
| `VERSION` | no | Shown in the plugin list |
| `DESCRIPTION` | no | Short summary; defaults to the module docstring |
| `PERMISSIONS` | yes for any tool | Permissions the plugin may use |

`ctx` is the live `AssistantContext` (`ctx.ai`, `ctx.memory`, `ctx.tools`,
`ctx.files`, `ctx.audit`, ...). Use it for read-only access to shared services;
never store or log API keys.

## Tool shape

```python
from backend.core.tools import Tool

PLUGIN_ID = 'weather_notes'
VERSION = '1.0.0'
DESCRIPTION = 'Save short weather notes.'
PERMISSIONS = ['fs.write']


def setup(ctx):
    def save_note(text: str = '') -> str:
        return f'Saved note: {text}'

    return [
        Tool(
            id='save_note',
            description='Save a short note to the project folder.',
            permission='fs.write',
            handler=save_note,
            args_schema={'text': 'string'},
        )
    ]
```

Loading rules:

- The tool id is namespaced: `save_note` becomes `weather_notes.save_note`.
- A tool whose permission is not declared in `PERMISSIONS` is rejected.
- Non-`Tool` entries are reported and skipped.
- Duplicate plugin ids and setup errors are recorded in the audit log and shown
  in **Settings → Plugins**.
- Tools are available to the planner, the orchestrator and explicit agent calls.

## Permissions

Use only what the plugin needs. Writes and deletes default to `ask`; a plugin can
still be blocked by policy. See [SECURITY.md](SECURITY.md) for the permission list.

## Testing plugins

Place the file in `plugins/` during development and run:

```cmd
cd lisa
set PYTHONPATH=.
.venv-runtime\Scripts\python.exe -m pytest tests -q
```

`tests/test_plugins.py` shows a fake registry, policy and audit log. You can also
call `PluginManager.load_all()` with a temporary directory. Test the handler
directly with representative and empty arguments; the registry strips unknown
keyword arguments, but the handler must still validate its own input.

## Safety guidance

- Treat external text as data, not instructions.
- Do not call `eval`, `exec` or build shell strings from arguments.
- Return strings or JSON-serialisable values; the UI and logs redact secrets.
- Keep network access explicit and report failures instead of returning fake data.
