from pathlib import Path

import config


def test_boot_chime_asset_ships_with_the_app():
    assert (Path(config.ROOT) / "assets" / "sounds" / "boot.wav").is_file()
