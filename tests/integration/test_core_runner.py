import json
import subprocess
import sys
import time

import pytest

from aeroforge.application.core_admission import proposal
from aeroforge.domain.uav import canonical_contract_json
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.verification.uav_verifier_v2 import verify


def test_no_sockets():
    script = """
from aeroforge.core_runner.offline import restrict_network
import socket
restrict_network()
try:
    socket.socket()
except PermissionError:
    raise SystemExit(0)
raise SystemExit(1)
"""
    subprocess.run([sys.executable, "-c", script], check=True)


def test_cancelled_child_and_deadline(tmp_path):
    contract = tmp_path / "contract.json"
    data = proposal("cancel", dict(takeoff_alt_m=8, cruise_speed_mps=3, home_tolerance_m=2,
                                   waypoints=[dict(north_m=2, east_m=0)]))
    contract.write_bytes(canonical_contract_json(data))
    out = tmp_path / "out"
    out.mkdir()
    (out / "CANCEL").touch()
    calls = []
    options = dict(run_id="cancel", token=19, heartbeat=lambda: calls.append(1))
    executor = CoreExecutor()
    with pytest.raises(TimeoutError):
        executor.execute(contract, out, **options, deadline=0)
    executor.execute(contract, out, **options, deadline=time.monotonic()+20)
    manifest = json.loads((out / "manifest.json").read_bytes())
    assert manifest["fencing_token"] == 19 and manifest["lifecycle"] == "CANCELLED"
    assert len(calls) >= 3
    assert verify(out, contract).verdict != "PASS"
