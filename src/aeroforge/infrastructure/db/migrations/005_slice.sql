CREATE TABLE reviews (
    task_id TEXT NOT NULL REFERENCES tasks(id),
    reviewer TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('APPROVE', 'REJECT')),
    findings_json TEXT NOT NULL,
    PRIMARY KEY (task_id, reviewer)
);

CREATE TABLE lesson_candidates (
    lesson_id TEXT PRIMARY KEY NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('CANDIDATE', 'VALIDATED', 'REJECTED', 'STALE', 'REVOKED')),
    claim TEXT NOT NULL,
    source_refs_json TEXT NOT NULL,
    scope TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    created_by TEXT NOT NULL,
    review_required INTEGER NOT NULL CHECK (review_required IN (0, 1)),
    regression_suite TEXT NOT NULL
);

CREATE TABLE slice_runs (
    project_id TEXT PRIMARY KEY NOT NULL REFERENCES projects(id),
    answer_sha256 TEXT,
    verification_json TEXT
);
