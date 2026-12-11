CREATE TABLE system_samples (
    id INTEGER PRIMARY KEY,
    captured_at REAL NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX system_samples_at ON system_samples(captured_at);
CREATE TABLE process_samples (
    sample_id INTEGER NOT NULL REFERENCES system_samples(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (sample_id, rank)
);
CREATE TABLE rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metric TEXT NOT NULL,
    threshold REAL NOT NULL,
    duration INTEGER NOT NULL,
    cooldown INTEGER NOT NULL,
    last_triggered REAL
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    rule_id INTEGER REFERENCES rules(id) ON DELETE SET NULL,
    captured_at REAL NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL
);
CREATE INDEX events_at ON events(captured_at);
CREATE TABLE profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    applications TEXT NOT NULL
);
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
PRAGMA user_version=1;
