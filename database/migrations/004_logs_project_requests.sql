-- 📪 Dibuat oleh Mark (github.com/Mark2415)
-- From version 3 to 4: an activity log for Admins, and requests to lead a project.
-- Only adds tables; existing data is untouched.

CREATE TABLE activity_logs (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_activity_logs_time ON activity_logs(created_at);

-- A PIC asks to lead a project; approval makes them its PIC.
CREATE TABLE project_requests (
    id           INTEGER PRIMARY KEY,
    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    requested_by INTEGER NOT NULL REFERENCES users(id),
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by   INTEGER REFERENCES users(id),
    decided_at   TEXT,
    reason       TEXT,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((status = 'pending') = (decided_by IS NULL))
);

CREATE UNIQUE INDEX idx_project_requests_pending ON project_requests(project_id, requested_by) WHERE status = 'pending';
