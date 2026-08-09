"""
Apply supabase/migrations/001_tournament_foundation.sql to Supabase.
Reads DATABASE_URL from .env (direct Postgres connection string).
Executes the entire migration in a single transaction.
Delete this script after use.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

import psycopg2

MIGRATION_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "supabase", "migrations", "001_tournament_foundation.sql",
)


def run() -> None:
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url:
        # Try DIRECT_URL as fallback
        db_url = os.environ.get("DIRECT_URL", "").strip()
    if not db_url:
        print("ERROR: DATABASE_URL (or DIRECT_URL) not found in environment.")
        sys.exit(1)

    print(f"Migration file : {MIGRATION_FILE}")
    print(f"DB URL key used: {'DATABASE_URL' if os.environ.get('DATABASE_URL') else 'DIRECT_URL'}")
    print(f"DB host        : (redacted for safety)")

    with open(MIGRATION_FILE, encoding="utf-8") as f:
        sql = f.read()

    print("\nConnecting to Supabase Postgres ...")
    conn = psycopg2.connect(db_url)
    conn.autocommit = False
    cur = conn.cursor()

    print("Applying migration (single transaction) ...")
    try:
        cur.execute(sql)
        conn.commit()
        print("\nMigration applied successfully.\n")
    except Exception as exc:
        conn.rollback()
        print(f"\nERROR — transaction rolled back.")
        print(f"Type   : {type(exc).__name__}")
        print(f"Message: {exc}")
        sys.exit(1)
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    run()
