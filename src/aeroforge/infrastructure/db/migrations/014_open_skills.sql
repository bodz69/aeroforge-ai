ALTER TABLE aero_requests ADD COLUMN routed_skill TEXT;
ALTER TABLE aero_requests ADD COLUMN route_reason TEXT;
ALTER TABLE aero_requests ADD COLUMN verdict TEXT;
ALTER TABLE aero_requests ADD COLUMN suggested_skill TEXT;
CREATE INDEX aero_request_suggested_skill ON aero_requests(suggested_skill);

CREATE TABLE aero_skill_proposals (
    id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL,
    domain TEXT NOT NULL,
    description TEXT NOT NULL,
    examples_json TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('human', 'gap')),
    status TEXT NOT NULL CHECK (status IN ('PROPOSED', 'ACCEPTED', 'BUILDING', 'VALIDATED', 'ACTIVE', 'REJECTED')),
    skill_name TEXT,
    submitted_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX aero_skill_proposals_status ON aero_skill_proposals(status, created_at);
CREATE INDEX aero_skill_proposals_skill_name ON aero_skill_proposals(skill_name);

CREATE TABLE aero_skill_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name TEXT NOT NULL,
    from_status TEXT CHECK (from_status IS NULL OR from_status IN ('DRAFT', 'VALIDATED', 'BASELINED', 'ACTIVE', 'RETIRED')),
    to_status TEXT NOT NULL CHECK (to_status IN ('DRAFT', 'VALIDATED', 'BASELINED', 'ACTIVE', 'RETIRED')),
    actor TEXT NOT NULL,
    reason TEXT,
    evidence_json TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX aero_skill_events_skill ON aero_skill_events(skill_name, event_id);
