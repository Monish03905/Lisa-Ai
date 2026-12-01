"""Isolated software-factory workspaces: copy, inspect, test, roll back, discard.

A workspace is a plain copy of a project under Lisa's data directory so that
model-generated edits and test runs never touch the user's original tree.
This is directory isolation plus explicit approvals, not OS-level sandboxing,
and nothing is executed unless the command itself is approved.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

_EXCLUDED_DIRS = {
    '.git', '.hg', '.svn', '__pycache__', 'node_modules', '.venv', 'venv', '.venv-runtime',
    'dist', 'build', '.pytest_cache', '.mypy_cache', '.idea', '.vscode', 'data',
}
_MAX_FILES = 20_000
_MAX_BYTES = 400 * 1024 * 1024


class FactoryError(RuntimeError):
    pass


def _slug(text: str) -> str:
    cleaned = ''.join(ch if ch.isalnum() or ch in '-_ ' else '' for ch in str(text))
    cleaned = '-'.join(part for part in cleaned.strip().lower().split() if part)
    return (cleaned or 'workspace')[:40]


def _digest(path: Path) -> str:
    handle = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            handle.update(block)
    return handle.hexdigest()


class SoftwareFactory:
    def __init__(self, root: Path, files, audit=None, *, timeout_seconds: int = 600) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.files = files
        self.audit = audit
        self.timeout_seconds = int(timeout_seconds)

    # ------------------------------------------------------------------
    # Workspace lifecycle
    # ------------------------------------------------------------------
    def _workspace(self, workspace_id: str) -> Path:
        candidate = (self.root / str(workspace_id)).resolve()
        if not candidate.is_relative_to(self.root.resolve()) or not candidate.is_dir():
            raise FactoryError(f'No workspace {workspace_id!r}.')
        return candidate

    def _meta(self, workspace_id: str) -> dict:
        path = self._workspace(workspace_id) / 'meta.json'
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}

    def create(self, source: str | Path, label: str = '') -> dict:
        origin = self.files.resolve_read(str(source))
        if not origin.is_dir():
            raise FactoryError('The sandbox source must be a project folder.')
        stamp = time.strftime('%Y%m%d-%H%M%S')
        workspace_id = f'{stamp}-{_slug(label or origin.name)}'
        folder = self.root / workspace_id
        work = folder / 'work'
        base = folder / 'base'
        file_count = 0
        total_bytes = 0
        for current, dirs, names in os.walk(origin):
            dirs[:] = [d for d in dirs if d not in _EXCLUDED_DIRS]
            for name in names:
                try:
                    total_bytes += (Path(current) / name).stat().st_size
                except OSError:
                    continue
                file_count += 1
                if file_count > _MAX_FILES or total_bytes > _MAX_BYTES:
                    raise FactoryError('Project is too large to sandbox safely.')
        ignore = shutil.ignore_patterns(*_EXCLUDED_DIRS)
        shutil.copytree(origin, work, ignore=ignore)
        shutil.copytree(origin, base, ignore=ignore)
        meta = {
            'id': workspace_id,
            'source': str(origin),
            'label': label or origin.name,
            'created_at': time.time(),
            'files': file_count,
        }
        (folder / 'meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
        if self.audit is not None:
            self.audit.log('factory.create', workspace=workspace_id, source=str(origin), files=file_count)
        return meta

    def list(self) -> list[dict]:
        items = []
        for entry in sorted(self.root.iterdir(), reverse=True):
            if not entry.is_dir():
                continue
            try:
                items.append(self._meta(entry.name))
            except Exception:
                continue
        return items

    def status(self, workspace_id: str) -> dict:
        meta = self._meta(workspace_id)
        return {**meta, 'changed': len(self.changed(workspace_id))}

    def changed(self, workspace_id: str) -> list[str]:
        folder = self._workspace(workspace_id)
        work, base = folder / 'work', folder / 'base'
        changes: list[str] = []
        for path in work.rglob('*'):
            if not path.is_file():
                continue
            relative = path.relative_to(work)
            original = base / relative
            if not original.is_file():
                changes.append(f'added: {relative.as_posix()}')
            elif path.stat().st_size != original.stat().st_size or _digest(path) != _digest(original):
                changes.append(f'changed: {relative.as_posix()}')
        for path in base.rglob('*'):
            if path.is_file() and not (work / path.relative_to(base)).exists():
                changes.append(f'deleted: {path.relative_to(base).as_posix()}')
        return changes

    def rollback(self, workspace_id: str) -> int:
        folder = self._workspace(workspace_id)
        work, base = folder / 'work', folder / 'base'
        restored = 0
        for path in work.rglob('*'):
            if path.is_file():
                relative = path.relative_to(work)
                if not (base / relative).exists():
                    path.unlink()
                    restored += 1
        for path in base.rglob('*'):
            if path.is_file():
                relative = path.relative_to(base)
                target = work / relative
                if not target.is_file() or _digest(target) != _digest(path):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, target)
                    restored += 1
        if self.audit is not None:
            self.audit.log('factory.rollback', workspace=workspace_id, restored=restored)
        return restored

    def discard(self, workspace_id: str) -> None:
        folder = self._workspace(workspace_id)
        shutil.rmtree(folder)
        if self.audit is not None:
            self.audit.log('factory.discard', workspace=workspace_id)

    # ------------------------------------------------------------------
    # Running commands inside the sandbox
    # ------------------------------------------------------------------
    def run(self, workspace_id: str, argv: list[str]) -> dict:
        folder = self._workspace(workspace_id)
        work = folder / 'work'
        if not argv or not all(isinstance(part, str) and part for part in argv):
            raise FactoryError('Give the command as a program plus arguments.')
        try:
            completed = subprocess.run(
                argv,
                cwd=str(work),
                capture_output=True,
                text=True,
                errors='replace',
                timeout=self.timeout_seconds,
                shell=False,
            )
            result = {
                'exit_code': completed.returncode,
                'stdout': completed.stdout[-8000:],
                'stderr': completed.stderr[-4000:],
                'timed_out': False,
            }
        except subprocess.TimeoutExpired as exc:
            result = {
                'exit_code': -1,
                'stdout': (exc.stdout or '')[-8000:] if isinstance(exc.stdout, str) else '',
                'stderr': (exc.stderr or '')[-4000:] if isinstance(exc.stderr, str) else '',
                'timed_out': True,
            }
        except FileNotFoundError:
            raise FactoryError(f'Command not found: {argv[0]}')
        if self.audit is not None:
            self.audit.log('factory.run', workspace=workspace_id, argv=argv, exit_code=result['exit_code'])
        return result
