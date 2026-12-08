"""Retention cleans task indexes and preserves durable workflow evidence."""

from agent_lease_mcp.config import Settings
from agent_lease_mcp.store import Store


def test_prune_removes_only_expired_standalone_task_indexes(tmp_path):
    store = Store(settings=Settings(tmp_path / 'room.db', 'codex', 1800))
    old = store.send('michal', 'codex', 'TEST ONLY old', kind='task',
                     paths=[str(tmp_path / 'old.py')], priority=42)
    fresh = store.send('michal', 'codex', 'TEST ONLY fresh', kind='task',
                       paths=[str(tmp_path / 'fresh.py')], priority=-1)
    pending = store.send('michal', 'codex', 'TEST ONLY pending', kind='task',
                         paths=[str(tmp_path / 'pending.py')], priority=7)
    reply = store.send('codex', 'michal', 'TEST ONLY answer', reply_to=old)
    with store._connect() as con:
        con.execute("UPDATE messages SET sent_at=0 WHERE id IN (?,?)", (old, pending))
        con.execute("UPDATE deliveries SET state='cancelled' WHERE message_id IN (?,?)", (old, fresh))
        assert not con.execute('PRAGMA foreign_key_check').fetchall()
    result = store.prune(30)
    assert result['messages'] == 1
    with store._connect() as con:
        for table in ('messages', 'task_metadata', 'task_paths', 'deliveries'):
            key = 'id' if table == 'messages' else 'message_id'
            assert con.execute(f'SELECT count(*) FROM {table} WHERE {key}=?', (old,)).fetchone()[0] == 0
            for retained in (fresh, pending):
                assert con.execute(f'SELECT count(*) FROM {table} WHERE {key}=?', (retained,)).fetchone()[0] == 1
        assert con.execute('SELECT reply_to FROM messages WHERE id=?', (reply,)).fetchone()[0] is None
        assert not con.execute('PRAGMA foreign_key_check').fetchall()
        assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert store.prune(30)['messages'] == 0


def test_prune_keeps_old_fix_and_research_evidence(tmp_path):
    store = Store(settings=Settings(tmp_path / 'room.db', 'codex', 1800))
    fix = store.send('michal', 'codex', 'TEST ONLY fix', kind='task',
                     fix_repo=str(tmp_path), fix_base='a' * 40, fix_allowed=['src'])
    research = store.send('michal', 'codex', 'TEST ONLY research', kind='task')
    with store._connect() as con:
        rid = con.execute("INSERT INTO research(requester,question,kind,state,created_at,deadline_at,"
                          "synth_minutes,budget_tokens) VALUES('codex','TEST ONLY','general','running',0,1e12,1,1000)").lastrowid
        con.execute('INSERT INTO research_msgs(message_id,research_id,role) VALUES(?,?,?)', (research, rid, 'part'))
        con.execute('INSERT INTO research_attempts(message_id,recipient,attempt,started_at) VALUES(?,?,1,0)', (research, 'codex'))
        con.execute('UPDATE messages SET sent_at=0 WHERE id IN (?,?)', (fix, research))
        con.execute("UPDATE deliveries SET state='succeeded' WHERE message_id IN (?,?)", (fix, research))
    assert store.prune(30)['messages'] == 0
    with store._connect() as con:
        assert con.execute('SELECT count(*) FROM messages WHERE id IN (?,?)', (fix, research)).fetchone()[0] == 2
        assert con.execute('SELECT count(*) FROM research_attempts').fetchone()[0] == 1
        assert not con.execute('PRAGMA foreign_key_check').fetchall()
