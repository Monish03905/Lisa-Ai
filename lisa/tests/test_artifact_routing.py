from backend.skills.artifacts import artifact_from_command


def test_artifact_command_routes_to_image_generator(monkeypatch):
    monkeypatch.setattr("backend.skills.artifacts.generate_image", lambda prompt: f"image:{prompt}")
    assert artifact_from_command("generate image a blue bird") == "image:a blue bird"
