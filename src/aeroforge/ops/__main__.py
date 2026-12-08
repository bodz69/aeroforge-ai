"""Command-line entry points for AeroForge operations."""

import argparse
import json
import os
import sqlite3
from pathlib import Path

from aeroforge.infrastructure.artifacts.cas import IntegrityError
from aeroforge.ops.backup import DATABASE_NAME, backup, restore, verify_backup
from aeroforge.ops.health import health, watchdog


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "backup", "restore", "verify-backup", "health", "watchdog"):
        command = subcommands.add_parser(name)
        command.add_argument("--data-dir", type=Path, default=Path(os.getenv("AEROFORGE_DATA_DIR", "var")))
        if name != "restore":
            command.add_argument("--database", type=Path)
        if name == "backup":
            command.add_argument("destination", type=Path)
            command.add_argument("--keep", type=int)
        if name in ("restore", "verify-backup"):
            command.add_argument("snapshot", type=Path)
        if name == "watchdog":
            command.add_argument("--once", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init":
            from contextlib import closing

            from aeroforge.infrastructure.db import LATEST_SCHEMA_VERSION, connect, migrate

            args.data_dir.mkdir(parents=True, exist_ok=True)
            database = args.database or args.data_dir / DATABASE_NAME
            with closing(connect(database)) as connection:
                migrate(connection)
            result: object = {"database": str(database), "schema_version": LATEST_SCHEMA_VERSION}
        elif args.command == "backup":
            path = backup(args.data_dir, args.destination, keep=args.keep, database=args.database)
            result = {"backup": str(path)}
        elif args.command == "restore":
            result = restore(args.snapshot, args.data_dir)
        elif args.command == "verify-backup":
            live = args.data_dir / DATABASE_NAME
            result = verify_backup(args.snapshot, database=args.database or (live if live.exists() else None))
        elif args.command == "health":
            result = health(args.data_dir, database=args.database)
        else:
            result = watchdog(args.data_dir, database=args.database)
            if "reaper_error" in result:
                print(json.dumps(result))
                return 1
    except (OSError, ValueError, sqlite3.Error, IntegrityError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
