CREATE TABLE artifacts (
    artifact_id TEXT PRIMARY KEY NOT NULL,
    logical_name TEXT NOT NULL,
    project_id TEXT NOT NULL REFERENCES projects(id),
    UNIQUE (project_id, logical_name)
);

CREATE TABLE artifact_revisions (
    artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    revision INTEGER NOT NULL CHECK (typeof(revision) = 'integer' AND revision > 0),
    content_sha256 TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'FINALIZED')),
    PRIMARY KEY (artifact_id, revision)
);

CREATE TRIGGER artifact_revisions_increasing
BEFORE INSERT ON artifact_revisions
WHEN EXISTS (
    SELECT 1 FROM artifact_revisions
    WHERE artifact_id = NEW.artifact_id AND revision >= NEW.revision
)
BEGIN
    SELECT RAISE(ABORT, 'Artifact revision must be newer than existing revisions');
END;

CREATE TRIGGER artifact_revisions_immutable
BEFORE UPDATE ON artifact_revisions
WHEN OLD.status = 'FINALIZED'
    OR OLD.artifact_id <> NEW.artifact_id
    OR OLD.revision <> NEW.revision
BEGIN
    SELECT RAISE(ABORT, 'Finalized revisions and revision identities are immutable');
END;

CREATE TRIGGER artifact_revisions_no_finalized_delete
BEFORE DELETE ON artifact_revisions
WHEN OLD.status = 'FINALIZED'
BEGIN
    SELECT RAISE(ABORT, 'Finalized revisions are immutable');
END;
