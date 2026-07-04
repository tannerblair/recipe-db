#!/usr/bin/env python3
"""One-time migration for M9: add cook_time_minutes/overall_rating/taste_rating/
effort_rating columns to the recipe table.

Safe to run more than once -- it checks which columns already exist and only adds
the ones that are missing, using stdlib sqlite3 only (no project dependencies needed).

Usage:
    python migrations/001_add_ratings_and_cook_time.py /path/to/app.db
"""
import sqlite3
import sys

NEW_COLUMNS = {
    "cook_time_minutes": "INTEGER",
    "overall_rating": "INTEGER",
    "taste_rating": "INTEGER",
    "effort_rating": "INTEGER",
}


def main(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        existing = {row[1] for row in conn.execute("PRAGMA table_info(recipe)")}
        for column, sql_type in NEW_COLUMNS.items():
            if column in existing:
                print(f"skip: {column} already exists")
                continue
            conn.execute(f"ALTER TABLE recipe ADD COLUMN {column} {sql_type}")
            print(f"added: {column}")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python 001_add_ratings_and_cook_time.py /path/to/app.db")
        sys.exit(1)
    main(sys.argv[1])
