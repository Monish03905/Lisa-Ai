import sys

import pytest

from backend.automation.files import SafeFiles
from backend.factory import FactoryError, SoftwareFactory
from backend.security.policy import SecurityPolicy


def _factory(tmp_path):
    policy = SecurityPolicy.defaults(tmp_path / 'policy.json')
    policy.read_roots = [tmp_path]
    policy.write_roots = [tmp_path]
    return SoftwareFactory(tmp_path / 'factory', SafeFiles(policy))


def _project(tmp_path):
    project = tmp_path / 'demo'
    (project / 'src').mkdir(parents=True)
    (project / 'src' / 'app.py').write_text('print("hi")\n', encoding='utf-8')
    (project / 'node_modules').mkdir()
    (project / 'node_modules' / 'junk.js').write_text('x', encoding='utf-8')
    return project


def test_sandbox_copy_excludes_heavy_dirs(tmp_path):
    factory = _factory(tmp_path)
    meta = factory.create(_project(tmp_path), label='demo')
    work = tmp_path / 'factory' / meta['id'] / 'work'
    assert (work / 'src' / 'app.py').is_file()
    assert not (work / 'node_modules').exists()
    listed = factory.list()
    assert listed and listed[0]['id'] == meta['id']


def test_changed_and_rollback(tmp_path):
    factory = _factory(tmp_path)
    meta = factory.create(_project(tmp_path))
    work = tmp_path / 'factory' / meta['id'] / 'work'

    (work / 'src' / 'app.py').write_text('print("changed")\n', encoding='utf-8')
    (work / 'extra.txt').write_text('new', encoding='utf-8')
    changes = factory.changed(meta['id'])
    assert 'changed: src/app.py' in changes
    assert 'added: extra.txt' in changes

    factory.rollback(meta['id'])
    assert factory.changed(meta['id']) == []
    assert (work / 'src' / 'app.py').read_text(encoding='utf-8') == 'print("hi")\n'
    assert not (work / 'extra.txt').exists()


def test_run_executes_inside_sandbox(tmp_path):
    factory = _factory(tmp_path)
    project = _project(tmp_path)
    meta = factory.create(project)
    result = factory.run(meta['id'], [sys.executable, '-c', 'print("sandboxed")'])
    assert result['exit_code'] == 0
    assert 'sandboxed' in result['stdout']
    assert (project / 'src' / 'app.py').read_text(encoding='utf-8') == 'print("hi")\n'


def test_run_rejects_empty_command_and_discard(tmp_path):
    factory = _factory(tmp_path)
    meta = factory.create(_project(tmp_path))
    with pytest.raises(FactoryError):
        factory.run(meta['id'], [])
    factory.discard(meta['id'])
    assert factory.list() == []
    with pytest.raises(FactoryError):
        factory.changed(meta['id'])
