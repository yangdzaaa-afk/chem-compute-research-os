CREATE TABLE sources (
    source_id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    content_hash TEXT,
    license TEXT,
    retrieved_at TEXT
);

CREATE TABLE documents (
    doc_id INTEGER PRIMARY KEY,
    path TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    source_id TEXT,
    url TEXT,
    source_type TEXT NOT NULL,
    tags TEXT,
    errors TEXT,
    workflow TEXT,
    versions TEXT,
    applicability TEXT,
    status TEXT NOT NULL,
    content_hash TEXT
);

CREATE VIRTUAL TABLE documents_fts USING fts5(
    title, body, tags, errors, workflow, applicability,
    content='documents', content_rowid='doc_id', tokenize='unicode61'
);

CREATE TABLE audit (path TEXT, action TEXT, reason TEXT);
