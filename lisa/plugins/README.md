# Lisa plugins

A Lisa plugin is a single Python file that declares its identity, the permissions it
needs, and a `setup(ctx)` function returning `Tool` objects. Plugins are ordinary
Python: only install ones you trust.

## Contract

```python
PLUGIN_ID = "my_plugin"          # required, unique
VERSION = "1.0.0"
DESCRIPTION = "What it does"
PERMISSIONS = ["fs.read"]        # required; only these may be used by its tools

def setup(ctx):
    def handler(query: str) -> str:
        ...
    return [Tool("search", "Description", "fs.read", handler, {"query": "string"})]
```

- Tool ids are namespaced automatically as `<PLUGIN_ID>.<tool id>`.
- Every tool permission must appear in `PERMISSIONS`, otherwise the tool is rejected.
- Permission levels (`allow`, `ask`, `deny`) come from `data/policy.json`, so plugins
  inherit the same approval and audit pipeline as built-in tools.
- `ctx` is the assistant context: `ctx.memory`, `ctx.ai`, `ctx.files`, `ctx.policy`,
  `ctx.audit`, `ctx.tools`, `ctx.tasks`, `ctx.agents`.
- Tools run in the orchestrator; they must return text (or JSON-serialisable data) and
  should raise on failure instead of pretending to succeed.

## Install

1. Copy the file into `%LOCALAPPDATA%\Lisa\skills`.
2. Open **Settings → Security** and set `plugins.install` to `allow`.
3. Restart Lisa. `list_plugins` shows what loaded and why anything was skipped.

The bundled example is [`example_system_info.py`](example_system_info.py) (loaded from
`lisa/plugins` automatically because the built-in directory is trusted).
