from backend.factory.self_improve import SelfImprovementError, SelfImprovement


def test_self_improvement_worktree_flow(tmp_path):
    files = _Files(tmp_path)
    engine = SelfImprovement(tmp_path / 'data', files)
    repo = _make_repo(tmp_path)

    meta = engine.start(repo, label='demo')
    work = tmp_path / 'data' / 'self' / meta['id'] / 'work'
    assert (work / 'app.txt').read_text(encoding='utf-8') == 'v1\n'
    assert meta['branch'].startswith('lisa/self-')

    (work / 'app.txt').write_text('v2\n', encoding='utf-8')
    assert 'app.txt' in engine.changed(meta['id'])[0]
    result = engine.run(meta['id'], ['git', 'status', '--short'])
    assert result['exit_code'] == 0

    committed = engine.commit(meta['id'], 'improve app')
    assert committed['sha']
    assert engine.changed(meta['id']) == []

    (work / 'app.txt').write_text('v3\n', encoding='utf-8')
    engine.rollback(meta['id'])
    assert (work / 'app.txt').read_text(encoding='utf-8') == 'v2\n'

    engine.discard(meta['id'])
    assert engine.list() == []


def test_self_improvement_blocks_security_edits(tmp_path):
    files = _Files(tmp_path)
    engine = SelfImprovement(tmp_path / 'data', files)
    repo = _make_repo(tmp_path)
    meta = engine.start(repo)
    work = tmp_path / 'data' / 'self' / meta['id'] / 'work'
    target = work / 'backend' / 'security'
    target.mkdir(parents=True)
    (target / 'gateway.py').write_text('# weakened\n', encoding='utf-8')
    try:
        engine.commit(meta['id'], 'oops')
    except SelfImprovementError as exc:
        assert 'authentication' in str(exc)
    else:
        raise AssertionError('expected SelfImprovementError')


class _Files:
    def __init__(self, root):
        self.root = root

    def resolve_read(self, raw):
        from pathlib import Path

        return Path(raw).resolve()


def _make_repo(tmp_path):
    import subprocess

    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
    subprocess.run(['git', 'config', 'user.email', 'lisa@test.local'], cwd=repo, check=True)
    subprocess.run(['git', 'config', 'user.name', 'Lisa Test'], cwd=repo, check=True)
    (repo / 'app.txt').write_text('v1\n', encoding='utf-8')
    subprocess.run(['git', 'add', '.'], cwd=repo, check=True)
    subprocess.run(['git', 'commit', '-qm', 'init'], cwd=repo, check=True)
    return repo
