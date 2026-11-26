# .opencode/tools/sqlite_profiler.py

import argparse
import json
import sqlite3
from pathlib import Path
from urllib.parse import quote


def connect(database: str) -> sqlite3.Connection:
    path = Path(database).resolve()
    uri = f"file:{quote(str(path))}?mode=ro"

    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")

    # Prevent write operations and attaching other databases.
    def authorizer(action, arg1, arg2, database_name, trigger):
        denied = {
            sqlite3.SQLITE_INSERT,
            sqlite3.SQLITE_UPDATE,
            sqlite3.SQLITE_DELETE,
            sqlite3.SQLITE_ATTACH,
            sqlite3.SQLITE_DETACH,
            sqlite3.SQLITE_ALTER_TABLE,
            sqlite3.SQLITE_TRANSACTION,
        }
        return sqlite3.SQLITE_DENY if action in denied else sqlite3.SQLITE_OK

    connection.set_authorizer(authorizer)
    return connection


def profile(connection, table: str, limit: int) -> dict:
    # Get column names and declared types.
    columns = connection.execute(
        f'PRAGMA table_info("{table.replace(chr(34), chr(34) * 2)}")'
    ).fetchall()

    if not columns:
        raise ValueError(f"Table not found: {table}")

    names = [column["name"] for column in columns]

    # Count NULL values in each column.
    expressions = [
        f'COUNT(*) FILTER (WHERE "{name.replace(chr(34), chr(34) * 2)}" IS NULL)'
        for name in names
    ]

    null_counts = connection.execute(
        f'SELECT {", ".join(expressions)} FROM "{table.replace(chr(34), chr(34) * 2)}"'
    ).fetchone()

    # Retrieve a small sample.
    sample = connection.execute(
        f'SELECT * FROM "{table.replace(chr(34), chr(34) * 2)}" LIMIT {limit}'
    ).fetchall()

    return {
        "table": table,
        "columns": [
            {
                "name": column["name"],
                "type": column["type"],
                "null_count": null_counts[index],
            }
            for index, column in enumerate(columns)
        ],
        "sample_rows": [dict(row) for row in sample],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database")
    parser.add_argument("--table")
    parser.add_argument("--query")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    limit = max(1, min(args.limit, 20))

    try:
        with connect(args.database) as connection:
            if args.table:
                result = profile(connection, args.table, limit)

            elif args.query:
                query = args.query.strip()

                if not query.lower().startswith(("select", "with")):
                    raise ValueError("Only SELECT queries are allowed")

                connection.set_progress_handler(lambda: 1, 1_000_000)

                cursor = connection.execute(query)
                rows = cursor.fetchmany(limit + 1)

                result = {
                    "columns": [col[0] for col in cursor.description],
                    "rows": [dict(row) for row in rows[:limit]],
                    "truncated": len(rows) > limit,
                }

            else:
                tables = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
                ).fetchall()

                result = {"tables": [row["name"] for row in tables]}

        print(json.dumps(result, default=str))

    except Exception as error:
        print(json.dumps({"error": str(error)}))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
