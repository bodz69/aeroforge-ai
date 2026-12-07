import json
import logging
from datetime import UTC, datetime

import pytest

from aeroforge.logging import JsonFormatter


def test_json_formatter_preserves_message_and_context() -> None:
    record = logging.getLogger("aeroforge.tests").makeRecord(
        "aeroforge.tests",
        logging.INFO,
        __file__,
        1,
        "received %s",
        ("two\nlines",),
        None,
        extra={"task_id": "task-42", "attempt": 1},
    )

    output = JsonFormatter().format(record)
    event = json.loads(output)

    assert len(output.splitlines()) == 1
    assert event["level"] == "INFO"
    assert event["logger"] == "aeroforge.tests"
    assert event["message"] == "received two\nlines"
    assert event["context"] == {"task_id": "task-42", "attempt": 1}
    assert datetime.fromisoformat(event["timestamp"]).tzinfo == UTC


def test_json_formatter_includes_exception() -> None:
    with pytest.raises(ValueError) as error:
        raise ValueError("invalid input")

    record = logging.LogRecord(
        "aeroforge.tests",
        logging.ERROR,
        __file__,
        1,
        "operation failed",
        (),
        (error.type, error.value, error.tb),
    )
    event = json.loads(JsonFormatter().format(record))

    assert "ValueError: invalid input" in event["exception"]
    assert event["message"] == "operation failed"
