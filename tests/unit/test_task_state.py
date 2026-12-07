import pytest

from aeroforge.domain.task import ALLOWED_TRANSITIONS, InvalidTransition, Task, TaskState, transition

DIAGRAM_EDGES = (
    (TaskState.DRAFT, TaskState.READY),
    (TaskState.READY, TaskState.LEASED),
    (TaskState.LEASED, TaskState.RUNNING),
    (TaskState.LEASED, TaskState.READY),
    (TaskState.RUNNING, TaskState.VERIFYING),
    (TaskState.RUNNING, TaskState.WAITING_APPROVAL),
    (TaskState.RUNNING, TaskState.RETRY_WAIT),
    (TaskState.RUNNING, TaskState.DEAD_LETTER),
    (TaskState.RUNNING, TaskState.CANCELLING),
    (TaskState.RUNNING, TaskState.INTERRUPTED),
    (TaskState.VERIFYING, TaskState.COMPLETED),
    (TaskState.VERIFYING, TaskState.READY),
    (TaskState.VERIFYING, TaskState.FAILED),
    (TaskState.WAITING_APPROVAL, TaskState.READY),
    (TaskState.RETRY_WAIT, TaskState.READY),
    (TaskState.CANCELLING, TaskState.CANCELLED),
    (TaskState.INTERRUPTED, TaskState.READY),
    (TaskState.INTERRUPTED, TaskState.FAILED),
)


def test_transition_table_matches_diagram():
    assert ALLOWED_TRANSITIONS.keys() == set(TaskState)
    assert {(state, to) for state, targets in ALLOWED_TRANSITIONS.items() for to in targets} == set(
        DIAGRAM_EDGES
    )


@pytest.mark.parametrize(("before", "after"), DIAGRAM_EDGES)
def test_allowed_transition(before, after):
    task = Task("task-1", before)
    assert transition(task, after) == Task(task.id, after)
    assert task.state == before


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (TaskState.DRAFT, TaskState.RUNNING),
        (TaskState.READY, TaskState.READY),
        (TaskState.LEASED, TaskState.CANCELLING),
        (TaskState.RUNNING, TaskState.FAILED),
        (TaskState.COMPLETED, TaskState.READY),
        (TaskState.CANCELLED, TaskState.DRAFT),
    ],
)
def test_disallowed_transition(before, after):
    with pytest.raises(InvalidTransition):
        transition(Task("task-1", before), after)
