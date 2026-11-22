import base64

from backend.skills import artifacts


def test_create_presentation_writes_openable_pptx(monkeypatch, tmp_path):
    monkeypatch.setattr(artifacts.os, "startfile", lambda _path: None, raising=False)
    monkeypatch.setattr(artifacts, "_json_from_gemini", lambda _prompt: {
        "title": "Test deck",
        "slides": [{"title": "One", "bullets": ["A fact"]}, {"title": "Two", "bullets": ["Another fact"]}],
    })
    monkeypatch.setattr(artifacts, "_name", lambda _prefix, _suffix: tmp_path / "deck.pptx")
    result = artifacts.create_presentation("test")
    from pptx import Presentation
    assert len(Presentation(tmp_path / "deck.pptx").slides) == 3
    assert "presentation" in result.lower()


def test_create_3d_blockout_exports_glb(monkeypatch, tmp_path):
    monkeypatch.setattr(artifacts.os, "startfile", lambda _path: None, raising=False)
    monkeypatch.setattr(artifacts, "_json_from_gemini", lambda _prompt: {
        "parts": [{"shape": "box", "size": [1, 2, 3], "position": [0, 0, 0], "color": "#56BDC8"}],
    })
    monkeypatch.setattr(artifacts, "_name", lambda _prefix, _suffix: tmp_path / "model.glb")
    result = artifacts.create_3d_blockout("a box")
    assert (tmp_path / "model.glb").stat().st_size > 100
    assert "blockout" in result.lower()


def test_generate_image_decodes_api_result(monkeypatch, tmp_path):
    monkeypatch.setattr(artifacts.os, "startfile", lambda _path: None, raising=False)
    monkeypatch.setattr(artifacts, "GOOGLE_API_KEY", "test-key")
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"output_image": {"data": base64.b64encode(b"image-bytes").decode(), "mime_type": "image/png"}}
    monkeypatch.setattr(artifacts.requests, "post", lambda *args, **kwargs: Response())
    monkeypatch.setattr(artifacts, "_name", lambda _prefix, _suffix: tmp_path / "image.png")
    result = artifacts.generate_image("a blue bird")
    assert (tmp_path / "image.png").read_bytes() == b"image-bytes"
    assert "image.png" in result
