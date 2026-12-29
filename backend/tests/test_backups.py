import os
import sqlite3


def test_backup_is_a_complete_consistent_copy(client, monkeypatch, tmp_path):
    from conftest import sign_up
    import app.backups as b
    sign_up(client, template="coffee")
    monkeypatch.setattr(b, "BACKUP_DIR", str(tmp_path))
    path = b.back_up_now()
    assert path and os.path.exists(path) and not os.path.exists(path + ".partial")
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT count(*) FROM items").fetchone()[0] > 5


def test_old_backups_are_pruned(monkeypatch, tmp_path):
    import app.backups as b
    monkeypatch.setattr(b, "BACKUP_DIR", str(tmp_path))
    for d in range(1, 21):                       # twenty nights in October
        (tmp_path / f"menuboard-202610{d:02d}.db").write_bytes(b"x")
    today = os.path.basename(b.back_up_now())
    kept = sorted(p.name for p in tmp_path.iterdir())
    assert len(kept) == b.KEEP and kept[-1] == today
    assert kept[0] == "menuboard-20261008.db"    # the oldest seven are gone
