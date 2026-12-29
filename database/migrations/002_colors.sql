-- 📪 Dibuat oleh Mark (github.com/Mark2415)
-- From version 1 to 2: own theme colours, project colour and code, per-user project look.
-- Only adds columns and a table. Existing rows keep their data.

ALTER TABLE users ADD COLUMN page_color TEXT CHECK (page_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]');
ALTER TABLE users ADD COLUMN menu_color TEXT CHECK (menu_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]');
ALTER TABLE users ADD COLUMN text_color TEXT CHECK (text_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]');
ALTER TABLE users ADD COLUMN table_color TEXT CHECK (table_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]');

-- SQLite needs a default for a new NOT NULL column; the UPDATE below replaces it.
ALTER TABLE projects ADD COLUMN code TEXT NOT NULL DEFAULT 'P' CHECK (code NOT GLOB '*[^A-Z0-9]*' AND length(code) BETWEEN 1 AND 6);
ALTER TABLE projects ADD COLUMN color TEXT NOT NULL DEFAULT '#2563eb' CHECK (color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]');
UPDATE projects SET code = 'P' || id;
CREATE UNIQUE INDEX idx_projects_code ON projects(code);

CREATE TABLE user_project_styles (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    code       TEXT CHECK (code NOT GLOB '*[^A-Z0-9]*' AND length(code) BETWEEN 1 AND 6),
    color      TEXT CHECK (color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    text_color TEXT CHECK (text_color GLOB '#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'),
    PRIMARY KEY (user_id, project_id)
);
