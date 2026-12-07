#!/usr/bin/env python3
"""Check an Answer.v1 response from a locally pinned Ollama model."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from time import monotonic
from uuid import uuid4

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.config import Settings
from aeroforge.domain.model import (
    BudgetExceeded,
    InvalidStructuredOutput,
    ModelBudget,
    ModelRequest,
    ModelTimeout,
    ModelTrace,
    ProviderError,
)
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument(
        "--registry", type=Path, default=MODEL_CONTRACTS / "registry.json",
        help="Registry file with the host model digest. The checked-in pin is a placeholder.",
    )
    args = parser.parse_args()

    start = monotonic()
    try:
        registry = ModelRegistry.load(args.registry)
        data_dir = Settings.from_env().data_dir
        data_dir.mkdir(parents=True, exist_ok=True)
        with closing(connect(data_dir / "model_traces.sqlite3")) as connection:
            migrate(connection)
            gateway = Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(connection).write)
            response = gateway.call(ModelRequest(
                model_profile=args.profile,
                messages=[{"role": "user", "content": "What is two plus two? Answer as a JSON string field named answer."}],
                response_schema="Answer.v1", tools=[], budget=ModelBudget(512, 128, 60),
                trace=ModelTrace(f"model-smoke-{uuid4()}", 1),
            ))
    except (
        BudgetExceeded, InvalidStructuredOutput, KeyError, ModelTimeout, OSError,
        ProviderError, TypeError, ValueError, sqlite3.Error,
    ) as exc:
        print(str(exc), file=sys.stderr)
        print(json.dumps({"ok": False, "latency_ms": (monotonic() - start) * 1000, "model_revision": None}))
        return 1

    print(json.dumps({"ok": True, "latency_ms": response.latency_ms, "model_revision": response.model_revision}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
