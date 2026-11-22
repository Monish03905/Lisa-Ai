from backend.memory.engine import MemoryEngine
from backend.memory.store import MemoryStore


class OfflineRouter:
    def embed(self, texts):
        raise RuntimeError('no remote embeddings')


def _engine(tmp_path):
    return MemoryEngine(MemoryStore(tmp_path / 'memory.db'), OfflineRouter())


def test_remember_search_edit_forget(tmp_path):
    engine = _engine(tmp_path)

    record = engine.remember('I prefer dark tea', kind='preference')
    assert record['updated'] is False
    assert 'dark tea' in record['message']

    found = engine.search('tea preference')
    assert found and found[0]['content'] == 'I prefer dark tea'

    updated = engine.edit(record['id'], content='I prefer green tea', importance=0.9)
    assert updated['content'] == 'I prefer green tea'
    assert updated['importance'] == 0.9

    again = engine.remember('I prefer green tea')
    assert again['updated'] is True

    deleted = engine.forget(record['id'])
    assert deleted['deleted'] is True
    assert engine.list_memories() == []


def test_empty_memory_is_rejected(tmp_path):
    engine = _engine(tmp_path)
    try:
        engine.remember('   ')
    except ValueError:
        pass
    else:
        raise AssertionError('expected ValueError')


def test_preferences_round_trip(tmp_path):
    engine = _engine(tmp_path)
    engine.set_preference('voice', 'calm')
    assert engine.preferences()['voice'] == 'calm'
