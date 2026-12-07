CREATE TABLE sources (
    source_id TEXT PRIMARY KEY NOT NULL,
    uri TEXT NOT NULL UNIQUE,
    trust_tier TEXT NOT NULL CHECK (trust_tier IN (
        'official', 'peer-reviewed', 'technical preprint', 'vendor blog',
        'general web', 'untrusted upload'
    ))
);

CREATE TABLE source_versions (
    version_order INTEGER PRIMARY KEY,
    source_version_id TEXT NOT NULL UNIQUE,
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    content_sha256 TEXT NOT NULL,
    provenance_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE (source_id, content_sha256)
);

CREATE INDEX source_versions_latest ON source_versions (source_id, version_order DESC);

CREATE TRIGGER source_versions_immutable
BEFORE UPDATE ON source_versions
BEGIN
    SELECT RAISE(ABORT, 'Source versions are immutable');
END;

CREATE TABLE chunks (
    rowid INTEGER PRIMARY KEY,
    chunk_id TEXT NOT NULL UNIQUE,
    source_version_id TEXT NOT NULL REFERENCES source_versions(source_version_id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    start_char INTEGER NOT NULL CHECK (start_char >= 0),
    end_char INTEGER NOT NULL CHECK (end_char > start_char),
    text TEXT NOT NULL,
    UNIQUE (source_version_id, ordinal)
);

CREATE VIRTUAL TABLE chunks_fts USING fts5(
    text, content='chunks', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER chunks_fts_insert AFTER INSERT ON chunks
BEGIN
    INSERT INTO chunks_fts (rowid, text) VALUES (NEW.rowid, NEW.text);
END;

CREATE TRIGGER chunks_fts_delete AFTER DELETE ON chunks
BEGIN
    INSERT INTO chunks_fts (chunks_fts, rowid, text) VALUES ('delete', OLD.rowid, OLD.text);
END;

CREATE TRIGGER chunks_fts_update AFTER UPDATE ON chunks
BEGIN
    INSERT INTO chunks_fts (chunks_fts, rowid, text) VALUES ('delete', OLD.rowid, OLD.text);
    INSERT INTO chunks_fts (rowid, text) VALUES (NEW.rowid, NEW.text);
END;
