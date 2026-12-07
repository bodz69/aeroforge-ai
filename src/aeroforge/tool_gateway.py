"""Wire the tool gateway to the production policy and sandbox adapters."""

import sqlite3
from pathlib import Path

from aeroforge.application.tool_gateway import ToolGateway
from aeroforge.infrastructure.db.tools import SqliteToolStore
from aeroforge.infrastructure.sandbox.worktree import Worktrees

_POLICY = Path(__file__).resolve().parents[2] / "policies" / "tools.v1.json"


def build_tool_gateway(
    connection: sqlite3.Connection, worktrees: Worktrees, *, policy: Path = _POLICY,
) -> ToolGateway:
    return ToolGateway(SqliteToolStore(connection), worktrees, policy)
