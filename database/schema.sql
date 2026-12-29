-- 📪 Dibuat oleh Mark (github.com/Mark2415)
-- Agenda app schema (SQLite dialect, for Turso).
-- Timestamps are UTC text: YYYY-MM-DD HH:MM:SS. due_date is a local date: YYYY-MM-DD.
-- Run PRAGMA foreign_keys = ON on every connection; SQLite leaves it off by default.

CREATE TABLE roles (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE,
    level INTEGER NOT NULL CHECK (level >= 1)
);

CREATE TABLE role_permissions (
    role_id    INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission TEXT NOT NULL,
    PRIMARY KEY (role_id, permission)
);

CREATE TABLE users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL COLLATE NOCASE UNIQUE,
    full_name     TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role_id       INTEGER NOT NULL REFERENCES roles(id),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    last_seen     TEXT,
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until  TEXT,
    theme         TEXT NOT NULL DEFAULT 'light',
    -- Used only when theme = 'custom'.
    page_color    TEXT CHECK (page_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    menu_color    TEXT CHECK (menu_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    text_color    TEXT CHECK (text_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    table_color   TEXT CHECK (table_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    task_view     TEXT NOT NULL DEFAULT 'list' CHECK (task_view IN ('list', 'calendar')),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- One row per lock, so Admins can be told about it.
CREATE TABLE login_locks (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    locked_at    TEXT NOT NULL,
    locked_until TEXT NOT NULL,
    -- NULL until an Admin closes the notice.
    seen_at      TEXT
);

-- For Admins. Entries older than a day are deleted by core/logs.py.
CREATE TABLE activity_logs (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE projects (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    pic_id     INTEGER REFERENCES users(id),
    -- Defaults chosen by the PIC; user_project_styles can replace them for one user.
    code       TEXT NOT NULL CHECK (code NOT GLOB '*[^A-Z0-9]*' AND length(code) BETWEEN 1 AND 6),
    color      TEXT NOT NULL DEFAULT '#2563eb' CHECK (color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE project_members (
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (project_id, user_id)
);

-- One user's own look for a project. NULL means: follow the project's default.
CREATE TABLE user_project_styles (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    code       TEXT CHECK (code NOT GLOB '*[^A-Z0-9]*' AND length(code) BETWEEN 1 AND 6),
    color      TEXT CHECK (color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    text_color TEXT CHECK (text_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    PRIMARY KEY (user_id, project_id)
);

CREATE TABLE tasks (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES projects(id),
    assignee_id INTEGER,
    title       TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    priority    INTEGER NOT NULL DEFAULT 2 CHECK (priority IN (1, 2, 3)), -- 1 is highest
    status      TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'in_progress', 'done')),
    due_date    TEXT CHECK (due_date IS NULL OR due_date IS date(due_date)),
    created_by  INTEGER NOT NULL REFERENCES users(id),
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- The assignee must belong to the same project as the task.
    FOREIGN KEY (project_id, assignee_id) REFERENCES project_members(project_id, user_id)
);

CREATE TABLE task_pins (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, task_id)
);

-- No password here: the admin sets a temporary one on approval.
CREATE TABLE account_requests (
    id           INTEGER PRIMARY KEY,
    project_id   INTEGER NOT NULL REFERENCES projects(id),
    requested_by INTEGER NOT NULL REFERENCES users(id),
    username     TEXT NOT NULL COLLATE NOCASE,
    full_name    TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by   INTEGER REFERENCES users(id),
    decided_at   TEXT,
    reason       TEXT,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((status = 'pending') = (decided_by IS NULL))
);

-- Staff proposals. An approved request creates the row in tasks, in the same transaction.
CREATE TABLE task_requests (
    id           INTEGER PRIMARY KEY,
    project_id   INTEGER NOT NULL,
    requested_by INTEGER NOT NULL,
    title        TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description  TEXT NOT NULL DEFAULT '',
    priority     INTEGER NOT NULL DEFAULT 2 CHECK (priority IN (1, 2, 3)),
    due_date     TEXT CHECK (due_date IS NULL OR due_date IS date(due_date)),
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by   INTEGER REFERENCES users(id),
    decided_at   TEXT,
    reason       TEXT,
    task_id      INTEGER UNIQUE REFERENCES tasks(id) ON DELETE SET NULL,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((status = 'pending') = (decided_by IS NULL)),
    CHECK (task_id IS NULL OR status = 'approved'),
    FOREIGN KEY (project_id, requested_by) REFERENCES project_members(project_id, user_id)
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

CREATE UNIQUE INDEX idx_projects_code ON projects(code);
CREATE INDEX idx_tasks_project ON tasks(project_id, status);
CREATE INDEX idx_tasks_assignee ON tasks(assignee_id, status);
CREATE INDEX idx_members_user ON project_members(user_id);
CREATE INDEX idx_task_requests_status ON task_requests(project_id, status);
CREATE UNIQUE INDEX idx_requests_pending ON account_requests(username) WHERE status = 'pending';
CREATE UNIQUE INDEX idx_project_requests_pending ON project_requests(project_id, requested_by) WHERE status = 'pending';

INSERT INTO roles (id, name, level) VALUES (1, 'Admin', 1), (2, 'PIC Proyek', 2), (3, 'Staff', 3);

-- Each role lists only its own permissions; higher roles inherit from lower ones in code.
INSERT INTO role_permissions (role_id, permission) VALUES
    (1, 'user.manage'), (1, 'role.manage'), (1, 'request.approve'), (1, 'presence.view'), (1, 'project.manage'),
    (2, 'request.create'), (2, 'task.manage'), (2, 'task.approve'), (2, 'report.view'),
    (3, 'task.view'), (3, 'task.progress'), (3, 'task.pin'), (3, 'task.request');
