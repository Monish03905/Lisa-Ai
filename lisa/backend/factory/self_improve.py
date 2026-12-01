"""Self-improvement engine: isolated git worktrees, diffs, commits, rollback.

Lisa proposes and applies changes on a dedicated branch inside a separate
worktree, never on the user's checked-out branch. Promotion is explicit and
guarded: changes touching the security package cannot be committed through
this engine, so authentication can never be disabled by self-modification.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from backend.factory.workspace import _slug

_PROTECTED_PREFIXES = ('backend/security', 'backend/auth', 'config.py')


class SelfImprovementError(RuntimeError):
    pass


class SelfImprovement:
    def __init__(self, root: Path, files, audit=None, *, timeout_seconds: int = 600) -> None:
        self.root = Path(root) / 'self'
        self.root.mkdir(parents=True, exist_ok=True)
        self.files = files
        self.audit = audit
        self.timeout_seconds = int(timeout_seconds)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _meta_path(self, workspace_id: str) -> Path:
        return self.root / f'{workspace_id}.json'

    def _load(self, workspace_id: str) -> dict:
        path = self._meta_path(workspace_id)
        if not path.is_file():
            raise SelfImprovementError(f'No self-improvement branch {workspace_id!r}.')
        return json.loads(path.read_text(encoding='utf-8'))

    def _git(self, cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        completed = subprocess.run(
            ['git', *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            errors='replace',
            timeout=self.timeout_seconds,
            shell=False,
        )
        if check and completed.returncode != 0:
            raise SelfImprovementError(completed.stderr.strip() or f'git {args[0]} failed')
        return completed

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self, repo: str | Path, label: str = '') -> dict:
        origin = self.files.resolve_read(str(repo))
        check = self._git(origin, 'rev-parse', '--is-inside-work-tree', check=False)
        if check.returncode != 0:
            raise SelfImprovementError('That folder is not a git repository.')
        stamp = time.strftime('%Y%m%d-%H%M%S')
        workspace_id = f'{stamp}-{_slug(label or origin.name)}'
        work = self.root / workspace_id / 'work'
        branch = f'lisa/self-{workspace_id}'
        added = self._git(origin, 'worktree', 'add', str(work), '-b', branch, check=False)
        if added.returncode != 0:
            raise SelfImprovementError(added.stderr.strip() or 'Could not create the worktree.')
        meta = {
            'id': workspace_id,
            'repo': str(origin),
            'work': str(work),
            'branch': branch,
            'created_at': time.time(),
            'label': label or origin.name,
        }
        self._meta_path(workspace_id).parent.mkdir(parents=True, exist_ok=True)
        self._meta_path(workspace_id).write_text(json.dumps(meta, indent=2), encoding='utf-8')
        if self.audit is not None:
            self.audit.log('self.start', workspace=workspace_id, repo=str(origin), branch=branch)
        return meta

    def list(self) -> list[dict]:
        items = []
        for entry in sorted(self.root.glob('*.json'), reverse=True):
            try:
                items.append(json.loads(entry.read_text(encoding='utf-8')))
            except Exception:
                continue
        return items

    def changed(self, workspace_id: str) -> list[str]:
        meta = self._load(workspace_id)
        result = self._git(Path(meta['work']), 'status', '--porcelain=v1', '-uall')
        lines = [line for line in result.stdout.splitlines() if line.strip()]
        return lines

    def diff(self, workspace_id: str, max_chars: int = 6000) -> str:
        meta = self._load(workspace_id)
        result = self._git(Path(meta['work']), 'diff', '--stat', check=False)
        stat = result.stdout.strip()
        result = self._git(Path(meta['work']), 'diff', check=False)
        return (stat + '\n\n' + result.stdout).strip()[:max_chars]

    def _changed_paths(self, workspace_id: str) -> list[str]:
        paths = []
        for line in self.changed(workspace_id):
            path = line[3:].strip()
            if ' -> ' in path:
                path = path.split(' -> ', 1)[1]
            paths.append(path.replace('\\', '/').strip('"'))
        return paths

    def commit(self, workspace_id: str, message: str) -> dict:
        meta = self._load(workspace_id)
        work = Path(meta['work'])
        paths = self._changed_paths(workspace_id)
        if not paths:
            raise SelfImprovementError('There are no changes to commit.')
        blocked = [path for path in paths if path.startswith(_PROTECTED_PREFIXES)]
        if blocked:
            raise SelfImprovementError(
                'Refusing to self-modify authentication/security files: ' + ', '.join(blocked[:5])
            )
        text = str(message or '').strip() or 'Lisa self-improvement proposal'
        self._git(work, 'add', '-A')
        self._git(work, 'commit', '-m', text)
        sha = self._git(work, 'rev-parse', '--short', 'HEAD').stdout.strip()
        if self.audit is not None:
            self.audit.log('self.commit', workspace=workspace_id, sha=sha, files=len(paths))
        return {'sha': sha, 'files': paths}

    def run(self, workspace_id: str, argv: list[str]) -> dict:
        meta = self._load(workspace_id)
        if not argv or not all(isinstance(part, str) and part for part in argv):
            raise SelfImprovementError('Give the command as a program plus arguments.')
        try:
            completed = subprocess.run(
                argv,
                cwd=meta['work'],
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
            raise SelfImprovementError(f'Command not found: {argv[0]}')
        if self.audit is not None:
            self.audit.log('self.run', workspace=workspace_id, argv=argv, exit_code=result['exit_code'])
        return result

    def rollback(self, workspace_id: str) -> str:
        meta = self._load(workspace_id)
        work = Path(meta['work'])
        self._git(work, 'reset', '--hard', 'HEAD')
        self._git(work, 'clean', '-fd')
        if self.audit is not None:
            self.audit.log('self.rollback', workspace=workspace_id)
        return f"Branch {meta['branch']} reset to its last commit."

    def discard(self, workspace_id: str) -> str:
        meta = self._load(workspace_id)
        repo = Path(meta['repo'])
        self._git(repo, 'worktree', 'remove', '--force', meta['work'], check=False)
        self._git(repo, 'branch', '-D', meta['branch'], check=False)
        self._meta_path(workspace_id).unlink(missing_ok=True)
        if self.audit is not None:
            self.audit.log('self.discard', workspace=workspace_id)
        return f"Discarded {meta['branch']} and its worktree."
