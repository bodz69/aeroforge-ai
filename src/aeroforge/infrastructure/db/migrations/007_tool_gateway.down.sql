DROP TABLE approvals;
DROP TABLE project_tool_acl;

ALTER TABLE audit_events RENAME TO tool_audit_events_v7;

CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO audit_events (id, task_id, from_state, to_state, actor, created_at)
SELECT id, task_id, from_state, to_state, actor, created_at FROM tool_audit_events_v7
WHERE event_type = 'task.transition';

DROP TABLE tool_audit_events_v7;
