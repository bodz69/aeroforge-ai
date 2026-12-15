CREATE TABLE uav_lesson_meta (
    lesson_id TEXT PRIMARY KEY NOT NULL REFERENCES lesson_candidates(lesson_id),
    family TEXT NOT NULL,
    error_label TEXT NOT NULL,
    episode_ids_json TEXT NOT NULL,
    gate_json TEXT,
    gate_report_sha256 TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX uav_lesson_pair ON uav_lesson_meta(family, error_label);
