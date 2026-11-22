from backend.skills.libre_hardware import _walk


def test_walk_finds_gpu_temp():
    tree = {
        'Text': 'PC',
        'Children': [
            {
                'Text': 'NVIDIA RTX',
                'Children': [
                    {
                        'Text': 'Temperatures',
                        'Children': [
                            {
                                'Text': 'GPU Core',
                                'SensorType': 'Temperature',
                                'Value': 72,
                            }
                        ],
                    }
                ],
            }
        ],
    }
    sensors = []
    _walk(tree, '', sensors)
    assert any(s['name'] == 'GPU Core' and s['value'] == 72 for s in sensors)
