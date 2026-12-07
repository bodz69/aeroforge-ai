"""Serve the local AeroForge HTTP API and UI."""

import argparse
import os
from pathlib import Path

from aeroforge.api.server import ApiServer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--data-dir", type=Path, required=True)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8780)
    serve.add_argument("--allow-remote", action="store_true")
    args = parser.parse_args()
    try:
        server = ApiServer(
            args.host, args.port, args.data_dir,
            token=os.environ.get("AEROFORGE_API_TOKEN", ""),
            approver=os.environ.get("AEROFORGE_API_APPROVER", ""),
            allow_remote=args.allow_remote,
        )
    except (ValueError, OSError) as error:
        serve.error(str(error))
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
