"""A database made by an older version gets the newer columns at start-up."""
import os
import tempfile

from sqlalchemy import create_engine, inspect, text


def test_missing_columns_are_added_with_their_defaults():
    from app.migrate import add_missing_columns
    path = os.path.join(tempfile.mkdtemp(), "old.db")
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:   # the stores table as phase 1 made it
        conn.execute(text("CREATE TABLE stores (id INTEGER PRIMARY KEY, public_id VARCHAR NOT NULL, name VARCHAR NOT NULL, "
                          "template VARCHAR NOT NULL, theme JSON NOT NULL, timezone VARCHAR NOT NULL, "
                          "sold_out_display VARCHAR NOT NULL, version INTEGER NOT NULL, created_at DATETIME NOT NULL)"))
        conn.execute(text("INSERT INTO stores VALUES (1, 'abc', 'Old shop', 'blank', '{}', 'UTC', 'strike', 3, '2026-11-01')"))
    added = add_missing_columns(engine)
    assert "stores.logo_upload_id" in added
    assert "logo_upload_id" in {c["name"] for c in inspect(engine).get_columns("stores")}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name, logo_upload_id FROM stores")).one() == ("Old shop", None)
    assert add_missing_columns(engine) == []      # running it again changes nothing
