"""Copy a SQLite snapshot to an EMPTY PostgreSQL database. Never overwrites a target."""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from twiggy.db import Database

TABLES = ["users","restaurants","dishes","tokens","carts","cart_items",
          "previews","orders","order_events","conversations","payments"]


def migrate(source_path, destination):
    if not destination.startswith(("postgres://","postgresql://")):
        raise ValueError("Destination must be PostgreSQL")
    source = sqlite3.connect(Path(source_path).resolve().as_uri()+"?mode=ro",uri=True)
    target = Database(destination)
    counts = {}
    try:
        source.execute("BEGIN")
        with target.connect(write=True) as conn:
            if any(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES):
                raise ValueError("Target contains data. Migration cancelled without copying.")
            for table in TABLES:
                if table == "payments" and not source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='payments'").fetchone():
                    counts[table] = 0  # Older local databases predate optional test payments.
                    continue
                cursor = source.execute(f"SELECT * FROM {table}")
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()
                with target.bulk(conn):
                    sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})"
                    for row in rows:
                        conn.execute(sql,row)
                counts[table] = len(rows)
            # Identity sequence must continue beyond imported SQLite event IDs.
            conn.execute("""SELECT setval(pg_get_serial_sequence('order_events','id'),
                            COALESCE((SELECT MAX(id) FROM order_events),1),
                            EXISTS(SELECT 1 FROM order_events))""")
            for table,count in counts.items():
                if conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] != count:
                    raise RuntimeError("Migration row count mismatch")
    finally:
        source.rollback()
        source.close()
    return counts


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",default="data/twiggy.sqlite3")
    args=parser.parse_args()
    url=os.getenv("DATABASE_URL","")
    if not url:
        raise SystemExit("Set DATABASE_URL privately before migrating")
    try:
        print(migrate(args.source,url))
    except Exception as exc:
        # Driver exceptions can include connection details. Keep these out of logs.
        raise SystemExit("Migration failed ("+type(exc).__name__+"). Target data was not overwritten.")
