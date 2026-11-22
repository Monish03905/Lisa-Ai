import pytest

from backend.skills import workspace
from backend.skills.workspace import _safe_name


def test_project_name_is_single_safe_component():
    assert "/" not in _safe_name("my app/../outside")
    assert "\\" not in _safe_name("my app\\outside")


def test_empty_project_name_rejected():
    with pytest.raises(ValueError):
        _safe_name(" . ")


def test_project_scaffold_stays_in_projects_root(monkeypatch, tmp_path):
    root = tmp_path / "LisaProjects"
    monkeypatch.setattr(workspace, "PROJECTS_HOME", root)
    monkeypatch.setattr(workspace, "_ask_for_files", lambda _description: [
        {"path": "README.md", "content": "# Sample"},
    ])
    monkeypatch.setattr(workspace.os, "startfile", lambda _path: None, raising=False)
    response = workspace.create_project("Sample", "a sample")
    assert (root / "Sample" / "README.md").read_text(encoding="utf-8") == "# Sample"
    assert "did not run" in response


def test_project_scaffold_rejects_parent_path_before_writing(monkeypatch, tmp_path):
    root = tmp_path / "LisaProjects"
    monkeypatch.setattr(workspace, "PROJECTS_HOME", root)
    monkeypatch.setattr(workspace, "_ask_for_files", lambda _description: [
        {"path": "../escape.txt", "content": "unsafe"},
    ])
    with pytest.raises(ValueError):
        workspace.create_project("Sample", "a sample")
    assert not root.exists()
