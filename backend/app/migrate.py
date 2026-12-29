"""Bring an existing database up to the current tables at start-up.

`create_all` makes missing tables but never changes existing ones, so a
column added in a later version would be missing from a live database.
This adds it. It only ever adds nullable columns, or columns with a plain
default it can write into the existing rows — never renames, drops or
retypes anything. Anything bigger needs a hand-written step.
"""
from sqlalchemy import inspect, text

from app.db import Base


def _default_sql(col):
    d = col.default
    if d is None or not d.is_scalar:
        return None
    v = d.arg
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return None


def add_missing_columns(engine) -> list[str]:
    added = []
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                default = _default_sql(col)
                if default is not None:
                    ddl += f" NOT NULL DEFAULT {default}" if not col.nullable else f" DEFAULT {default}"
                elif not col.nullable:
                    raise RuntimeError(f"{table.name}.{col.name} is NOT NULL with no plain default; add it by hand.")
                conn.execute(text(ddl))
                added.append(f"{table.name}.{col.name}")
    return added
