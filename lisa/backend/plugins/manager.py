"""Plugin/skill loader with declared permissions and namespaced tools."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path

from backend.core.tools import Tool


@dataclass
class PluginInfo:
    id: str
    version: str
    description: str
    path: str
    permissions: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    doc: str = ''


class PluginManager:
    def __init__(self, registry, policy, audit, dirs: list[Path]) -> None:
        self.registry = registry
        self.policy = policy
        self.audit = audit
        self.dirs = [Path(item) for item in dirs]
        self.loaded: dict[str, PluginInfo] = {}
        self.errors: list[str] = []
        self.skipped: list[str] = []

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_all(self, ctx, *, include_user: bool = True) -> list[str]:
        loaded: list[str] = []
        for index, directory in enumerate(self.dirs):
            if not directory.is_dir():
                continue
            is_user = index > 0
            if is_user and not include_user:
                continue
            if is_user and self.policy.level('plugins.install') != 'allow':
                self.skipped.append(
                    f'{directory}: user plugins are disabled (plugins.install is '
                    f'"{self.policy.level("plugins.install")}").'
                )
                continue
            for path in sorted(directory.glob('*.py')):
                if path.name.startswith('_'):
                    continue
                plugin_id = self._load_file(ctx, path)
                if plugin_id:
                    loaded.append(plugin_id)
        return loaded

    def _load_file(self, ctx, path: Path) -> str | None:
        module_name = f'lisa_plugin_{path.stem}_{abs(hash(str(path))) % 100000}'
        try:
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                raise ImportError('could not create an import spec')
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
        except Exception as exc:
            self.errors.append(f'{path.name}: {type(exc).__name__}: {exc}')
            self.audit.log('plugin.error', path=str(path), error=str(exc))
            return None

        plugin_id = str(getattr(module, 'PLUGIN_ID', '') or path.stem).strip()
        if plugin_id in self.loaded:
            self.errors.append(f'{path.name}: plugin id "{plugin_id}" is already loaded.')
            return None
        setup = getattr(module, 'setup', None)
        if not callable(setup):
            self.errors.append(f'{path.name}: no setup(ctx) function.')
            return None
        declared = [str(item) for item in getattr(module, 'PERMISSIONS', []) or []]
        try:
            product = setup(ctx)
        except Exception as exc:
            self.errors.append(f'{plugin_id}: setup failed: {type(exc).__name__}: {exc}')
            self.audit.log('plugin.error', plugin=plugin_id, error=str(exc))
            return None

        if isinstance(product, dict):
            tools = product.get('tools') or []
        else:
            tools = product or []
        if not isinstance(tools, list):
            self.errors.append(f'{plugin_id}: setup must return a list of Tool objects.')
            return None

        accepted: list[str] = []
        for item in tools:
            if not isinstance(item, Tool):
                self.errors.append(f'{plugin_id}: ignoring non-Tool entry {item!r}.')
                continue
            if item.permission not in declared:
                self.errors.append(
                    f'{plugin_id}: tool {item.id} uses undeclared permission "{item.permission}".'
                )
                continue
            if not item.id.startswith(f'{plugin_id}.'):
                item.id = f'{plugin_id}.{item.id}'
            self.registry.register(item)
            accepted.append(item.id)

        info = PluginInfo(
            id=plugin_id,
            version=str(getattr(module, 'VERSION', '1.0')),
            description=str(getattr(module, 'DESCRIPTION', '') or (module.__doc__ or '').strip()[:200]),
            path=str(path),
            permissions=declared,
            tools=accepted,
            doc=(module.__doc__ or '').strip(),
        )
        self.loaded[plugin_id] = info
        self.audit.log('plugin.load', plugin=plugin_id, path=str(path), tools=accepted, permissions=declared)
        return plugin_id

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    def list(self) -> list[dict]:
        return [
            {
                'id': info.id,
                'version': info.version,
                'description': info.description,
                'permissions': info.permissions,
                'tools': info.tools,
                'path': info.path,
            }
            for info in self.loaded.values()
        ]

    def describe(self) -> str:
        lines = [
            f'- {info.id} v{info.version}: {info.description or "(no description)"} '
            f'[tools: {", ".join(info.tools) or "none"}; permissions: {", ".join(info.permissions) or "none"}]'
            for info in self.loaded.values()
        ]
        if not lines:
            lines.append('- No plugins loaded.')
        if self.skipped:
            lines.extend(f'- skipped: {item}' for item in self.skipped)
        if self.errors:
            lines.extend(f'- error: {item}' for item in self.errors)
        return '\n'.join(lines)
