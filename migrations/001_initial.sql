CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    ai_consent INTEGER NOT NULL DEFAULT 0 CHECK (ai_consent IN (0,1)),
    ai_consent_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    access_hash TEXT NOT NULL UNIQUE,
    refresh_hash TEXT NOT NULL UNIQUE,
    access_expires_at TEXT NOT NULL,
    refresh_expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions(user_id);
CREATE TABLE IF NOT EXISTS moods (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    local_date TEXT NOT NULL,
    mood_enc TEXT NOT NULL,
    note_enc TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, local_date)
);
CREATE INDEX IF NOT EXISTS moods_user_date_idx ON moods(user_id,local_date);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('reflection','practice')),
    topic TEXT,
    target_enc TEXT NOT NULL,
    custom_topic_enc TEXT NOT NULL,
    external_ai INTEGER NOT NULL DEFAULT 0 CHECK (external_ai IN (0,1)),
    state TEXT NOT NULL CHECK (state IN ('active','finished')),
    reflection_enc TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 0,
    local_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id,client_id)
);
CREATE INDEX IF NOT EXISTS conv_user_date_idx ON conversations(user_id,local_date);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user','guide')),
    body_enc TEXT NOT NULL,
    client_message_id TEXT,
    provider TEXT NOT NULL CHECK (provider IN ('local','openai','user')),
    created_at TEXT NOT NULL,
    UNIQUE(conversation_id,seq),
    UNIQUE(conversation_id,client_message_id)
);
CREATE TABLE IF NOT EXISTS media (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL UNIQUE,
    format TEXT NOT NULL CHECK (format IN ('audio','video')),
    content_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
    created_at TEXT NOT NULL,
    UNIQUE(id,user_id)
);
CREATE INDEX IF NOT EXISTS media_user_idx ON media(user_id);
CREATE TABLE IF NOT EXISTS letters (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT,
    format TEXT NOT NULL CHECK (format IN ('text','audio','video')),
    recipient_enc TEXT NOT NULL,
    body_enc TEXT NOT NULL,
    media_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('draft','saved')),
    version INTEGER NOT NULL DEFAULT 0,
    local_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    saved_at TEXT,
    UNIQUE(user_id,client_id),
    FOREIGN KEY(media_id,user_id) REFERENCES media(id,user_id) DEFERRABLE INITIALLY DEFERRED
);
CREATE INDEX IF NOT EXISTS letters_user_date_idx ON letters(user_id,local_date);
CREATE TABLE IF NOT EXISTS shares (
    id TEXT PRIMARY KEY,
    letter_id TEXT NOT NULL REFERENCES letters(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shares_letter_idx ON shares(letter_id);
CREATE TABLE IF NOT EXISTS rests (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    local_date TEXT NOT NULL,
    duration_seconds INTEGER NOT NULL CHECK (duration_seconds >= 1 AND duration_seconds <= 300),
    created_at TEXT NOT NULL,
    UNIQUE(user_id,client_id)
);
CREATE INDEX IF NOT EXISTS rests_user_date_idx ON rests(user_id,local_date);
