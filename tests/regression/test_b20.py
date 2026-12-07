"""B20: A worker crash after LEASED strands the task indefinitely."""

import signal
import subprocess
import sys
from contextlib import closing
from select import select

from aeroforge.application.tasks import TaskService
from aeroforge.domain.task import TaskState
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue

_WORKER = """
import signal
import sys

from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue

queue = SqliteWorkerQueue(connect(sys.argv[1]), lambda: 100)
lease = queue.claim_next("crashed", 10)
print(lease.token, flush=True)
signal.pause()
"""


def test_reaper_recovers_worker_killed_after_leased(tmp_path):
    database = tmp_path / "worker.sqlite"
    with closing(connect(database)) as connection:
        migrate(connection)
        connection.execute("INSERT INTO projects VALUES ('project')")
        connection.execute("INSERT INTO requirement_versions VALUES ('req', 'project', 1, 'digest')")
        connection.execute(
            "INSERT INTO tasks (id, project_id, requirement_version_id, idempotency_key, available_at) "
            "VALUES ('task', 'project', 'req', 'key', 0)",
        )
        queue = SqliteWorkerQueue(connection, lambda: 111)
        TaskService(queue).change_state("task", TaskState.READY, "operator")

        with subprocess.Popen(
            [sys.executable, "-c", _WORKER, database], stdout=subprocess.PIPE, text=True,
        ) as process:
            try:
                assert select([process.stdout], [], [], 5)[0]
                token = int(process.stdout.readline())
                assert queue.get("task").state is TaskState.LEASED
            finally:
                process.kill()
            assert process.wait(timeout=5) == -signal.SIGKILL

        assert queue.reap_expired(109) == 0
        assert queue.reap_expired(111) == 1
        assert queue.get("task").state is TaskState.READY
        lease = queue.claim_next("replacement", 10)
        assert lease is not None and lease.token == token + 1
        queue.start(lease)
        assert queue.get("task").state is TaskState.RUNNING
