# Lisa application

The desktop assistant source. Requirements: Windows 10/11 and Python 3.11.

Quick start from Command Prompt:

```cmd
install.cmd
copy .env.example .env
:: edit .env and set at least one provider API key, then:
start.cmd
```

`enroll-voice.cmd` is optional voice enrollment; `startup.cmd` runs once to
start Lisa at Windows sign-in.

Documentation:

- [Architecture](docs/ARCHITECTURE.md) — modules, request flow, storage
- [Configuration](docs/CONFIGURATION.md) — every environment variable
- [Security](docs/SECURITY.md) — permissions, approvals, audit log, secrets
- [Plugins](docs/PLUGINS.md) — writing and installing tools
- [Roadmap](docs/ROADMAP.md) — delivered and planned work

Run the tests with `python -m pytest tests -q` from this folder.
