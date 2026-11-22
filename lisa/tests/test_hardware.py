from backend.skills.hardware import describe_disk, disk_from_command, gpu_from_command


def test_disk_command():
    assert disk_from_command('check disk space') is not None


def test_disk_summary():
    assert 'free' in describe_disk().lower()


def test_gpu_command_phrase():
    assert gpu_from_command('what is my gpu temperature') is not None
