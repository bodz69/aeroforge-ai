CREATE TABLE lesson_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lesson_id TEXT NOT NULL REFERENCES lesson_candidates(lesson_id),
    actor TEXT NOT NULL CHECK (length(actor) > 0),
    actor_role TEXT,
    from_status TEXT CHECK (from_status IN ('CANDIDATE', 'VALIDATED', 'REJECTED', 'STALE', 'REVOKED')),
    to_status TEXT NOT NULL CHECK (to_status IN ('CANDIDATE', 'VALIDATED', 'REJECTED', 'STALE', 'REVOKED')),
    reason TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL,
    policy_sha256 TEXT,
    rollback_to_event_id INTEGER REFERENCES lesson_events(event_id),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (to_status <> 'VALIDATED' OR
           (actor_role IS 'reviewer' AND policy_sha256 IS NOT NULL))
);

CREATE INDEX lesson_events_history ON lesson_events(lesson_id, event_id);

-- Record the initial state of rows already present. Legacy validations must go through review.
UPDATE lesson_candidates SET status = 'CANDIDATE' WHERE status = 'VALIDATED';
INSERT INTO lesson_events (lesson_id, actor, to_status, reason, evidence_refs_json)
SELECT lesson_id, coalesce(nullif(created_by, ''), 'migration'), status,
       'migration_baseline', source_refs_json
FROM lesson_candidates;

CREATE TRIGGER lessons_candidate_only
BEFORE INSERT ON lesson_candidates WHEN NEW.status <> 'CANDIDATE'
BEGIN
    SELECT RAISE(ABORT, 'New lessons must be candidates');
END;

CREATE TRIGGER lessons_record_candidate
AFTER INSERT ON lesson_candidates
BEGIN
    INSERT INTO lesson_events (lesson_id, actor, to_status, reason, evidence_refs_json)
    VALUES (NEW.lesson_id, NEW.created_by, NEW.status, 'candidate_created', NEW.source_refs_json);
END;

CREATE TRIGGER lesson_events_check_transition
BEFORE INSERT ON lesson_events WHEN NEW.from_status IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Invalid lesson transition')
    WHERE NOT EXISTS (
        SELECT 1 FROM lesson_candidates
        WHERE lesson_id = NEW.lesson_id AND status = NEW.from_status
          AND (NEW.to_status <> 'VALIDATED' OR created_by <> NEW.actor)
    ) OR NOT (
        (NEW.rollback_to_event_id IS NULL AND (
            (NEW.from_status = 'CANDIDATE' AND NEW.to_status IN ('VALIDATED', 'REJECTED')
             AND NEW.actor_role IS 'reviewer')
            OR (NEW.from_status = 'VALIDATED' AND NEW.to_status IN ('STALE', 'REVOKED'))
        )) OR (
            NEW.actor_role IS 'reviewer' AND EXISTS (
                SELECT 1 FROM lesson_events
                WHERE event_id = NEW.rollback_to_event_id
                  AND lesson_id = NEW.lesson_id AND to_status = NEW.to_status
            )
        )
    );
END;

CREATE TRIGGER lesson_events_apply_transition
AFTER INSERT ON lesson_events WHEN NEW.from_status IS NOT NULL
BEGIN
    UPDATE lesson_candidates SET status = NEW.to_status WHERE lesson_id = NEW.lesson_id;
END;

CREATE TRIGGER lessons_require_event
BEFORE UPDATE OF status ON lesson_candidates WHEN NEW.status <> OLD.status
BEGIN
    SELECT RAISE(ABORT, 'Lesson status changes require a matching event')
    WHERE NOT EXISTS (
        SELECT 1 FROM lesson_events
        WHERE event_id = (SELECT max(event_id) FROM lesson_events WHERE lesson_id = OLD.lesson_id)
          AND from_status = OLD.status AND to_status = NEW.status
    );
END;

CREATE TRIGGER lessons_keep_validated_payload
BEFORE UPDATE OF lesson_id, claim, source_refs_json, scope, confidence, created_by,
                 review_required, regression_suite ON lesson_candidates
WHEN OLD.status = 'VALIDATED' OR NEW.status = 'VALIDATED'
BEGIN
    SELECT RAISE(ABORT, 'Validated lesson payload is immutable');
END;

CREATE TRIGGER lesson_events_no_update
BEFORE UPDATE ON lesson_events
BEGIN
    SELECT RAISE(ABORT, 'Lesson events are append-only');
END;

CREATE TRIGGER lesson_events_no_replace
BEFORE INSERT ON lesson_events
WHEN EXISTS (SELECT 1 FROM lesson_events WHERE event_id = NEW.event_id)
BEGIN
    SELECT RAISE(ABORT, 'Lesson events are append-only');
END;

CREATE TRIGGER lesson_events_no_delete
BEFORE DELETE ON lesson_events
BEGIN
    SELECT RAISE(ABORT, 'Lesson events are append-only');
END;

CREATE VIEW lesson_source_supersessions AS
SELECT DISTINCT lesson.lesson_id, lesson.source_refs_json, newer.source_version_id
FROM lesson_candidates AS lesson
JOIN json_each(CASE WHEN json_valid(lesson.source_refs_json)
                   THEN lesson.source_refs_json ELSE '[]' END) AS ref
JOIN source_versions AS older ON older.source_version_id = json_extract(
    CASE WHEN ref.type = 'object' THEN ref.value ELSE '{}' END, '$.version_id')
JOIN source_versions AS newer ON newer.source_id = older.source_id
                             AND newer.version_order > older.version_order
WHERE lesson.status = 'VALIDATED';

CREATE TRIGGER lessons_stale_on_ingest
AFTER INSERT ON source_versions
BEGIN
    INSERT INTO lesson_events (lesson_id, actor, from_status, to_status, reason, evidence_refs_json)
    SELECT lesson_id, 'source_ingest', 'VALIDATED', 'STALE', 'source_superseded',
           json_insert(source_refs_json, '$[#]', json_object(
               'version_id', NEW.source_version_id, 'sha256', NEW.content_sha256))
    FROM lesson_source_supersessions WHERE source_version_id = NEW.source_version_id;
END;
