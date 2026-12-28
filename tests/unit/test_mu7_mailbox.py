import json

import pytest

from aeroforge.core_runner_v3.mailbox import delay_ticks, exchange, publish


def test_timeout_and_cancel(tmp_path):
    with pytest.raises(InterruptedError):
        exchange(tmp_path, {}, lambda: True)
    reply, wait = exchange(tmp_path, {}, lambda: False, 0.01)
    assert wait >= 0.01 and reply["command"] == "RTL" and delay_ticks(reply) == 72000
    assert json.loads((tmp_path / "reply-1.json").read_bytes()) == reply


def test_replay_without_host_delay(tmp_path):
    actual = dict(command="LAND", latency_s=121.001)
    publish(tmp_path / "reply-1.json", actual)
    reply, _ = exchange(tmp_path, {}, lambda: False)
    assert actual == reply and delay_ticks(reply) == 48401
