import sqlite3
import time

from backend.memory.engine import MemoryEngine
from backend.memory.store import MemoryStore


class OfflineRouter:
    def embed(self, texts):
        raise RuntimeError('no remote embeddings')


def _engine(tmp_path):
    return MemoryEngine(MemoryStore(tmp_path / 'memory.db'), OfflineRouter())


def test_expiring_memory_is_purged(tmp_path):
    engine = _engine(tmp_path)
    engine.remember('temporary coupon code', expires_days=1)
    engine.remember('permanent fact')
    assert len(engine.list_memories()) == 2

    engine.store._conn.execute(
        "UPDATE memories SET expires_at=? WHERE content='temporary coupon code'",
        (time.time() - 5,),
    )
    engine.store._conn.commit()

    assert len(engine.store.expired_memory_ids()) == 1
    assert engine.expire() == 1
    contents = [item['content'] for item in engine.list_memories()]
    assert contents == ['permanent fact']


def test_backup_and_restore_round_trip(tmp_path):
    engine = _engine(tmp_path)
    engine.remember('keep me')
    backup = engine.backup()
    assert backup.is_file()

    engine.remember('drop me')
    assert len(engine.list_memories()) == 2

    safety = engine.restore(backup)
    assert safety.is_file()
    contents = [item['content'] for item in engine.list_memories()]
    assert contents == ['keep me']

    engine.remember('after restore')
    assert len(engine.list_memories()) == 2


def test_correct_replaces_content(tmp_path):
    engine = _engine(tmp_path)
    record = engine.remember('I live in Hyderabad')
    fixed = engine.correct(record['id'], 'I live in Bengaluru')
    assert fixed['content'] == 'I live in Bengaluru'
    assert engine.correct(9999, 'nope') is None


def test_legacy_database_gets_expires_at_column(tmp_path):
    path = tmp_path / 'legacy.db'
    legacy = sqlite3.connect(str(path))
    legacy.execute(
        'CREATE TABLE memories (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, '
        'content TEXT NOT NULL, importance REAL NOT NULL DEFAULT 0.5, '
        "source TEXT NOT NULL DEFAULT 'user', tags TEXT NOT NULL DEFAULT '[]', "
        'embedding BLOB, embedding_model TEXT, created_at REAL NOT NULL, '
        'updated_at REAL NOT NULL, last_used_at REAL)'
    )
    legacy.commit()
    legacy.close()

    store = MemoryStore(path)
    columns = {row[1] for row in store._conn.execute('PRAGMA table_info(memories)')}
    assert 'expires_at' in columns
    store.close()
