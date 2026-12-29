-- 📪 Dibuat oleh Mark (github.com/Mark2415)
-- From version 2 to 3: lock an account after repeated wrong passwords and tell the Admins.
-- Only adds columns and a table. Existing rows keep their data.

ALTER TABLE users ADD COLUMN failed_logins INTEGER NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN locked_until TEXT;

CREATE TABLE login_locks (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    locked_at    TEXT NOT NULL,
    locked_until TEXT NOT NULL,
    -- NULL until an Admin closes the notice.
    seen_at      TEXT
);
