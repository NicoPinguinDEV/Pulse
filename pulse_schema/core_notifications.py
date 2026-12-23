"""SQLite definitions for core storage."""

SQL = """
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                kind TEXT DEFAULT 'info',
                url TEXT DEFAULT '/pulse-inbox',
                read_at TEXT,
                created_at TEXT NOT NULL,
                dedupe_key TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, read_at, created_at);
            CREATE INDEX IF NOT EXISTS idx_notifications_dedupe ON notifications(user_id, dedupe_key, created_at);

            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                assignee_id TEXT,
                assignee_name TEXT,
                creator_id TEXT NOT NULL,
                creator_name TEXT NOT NULL,
                status TEXT DEFAULT 'open',
                priority TEXT DEFAULT 'normal',
                due_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                archived_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, due_at);
            CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assignee_id, status);
            CREATE INDEX IF NOT EXISTS idx_tasks_creator ON tasks(creator_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS task_history (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT,
                old_priority TEXT,
                new_priority TEXT,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_task_history_task ON task_history(task_id, created_at);

            CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY,
                channel_id TEXT UNIQUE,
                guild_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                category TEXT NOT NULL,
                status TEXT DEFAULT 'open',
                priority TEXT DEFAULT 'normal',
                claimed_by_id TEXT,
                claimed_by_name TEXT,
                opened_at TEXT NOT NULL,
                claimed_at TEXT,
                closed_at TEXT,
                close_reason TEXT DEFAULT '',
                rating INTEGER,
                rating_comment TEXT DEFAULT '',
                transcript_path TEXT DEFAULT '',
                closed_by_id TEXT,
                closed_by_name TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, priority, opened_at);
            CREATE INDEX IF NOT EXISTS idx_tickets_claimed ON tickets(claimed_by_id, status);
            CREATE INDEX IF NOT EXISTS idx_tickets_category_status ON tickets(category, status);
            CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id, opened_at DESC);

            CREATE TABLE IF NOT EXISTS ticket_events (
                id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ticket_events_ticket ON ticket_events(ticket_id, created_at);

            CREATE TABLE IF NOT EXISTS ticket_internal_notes (
                note_id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL,
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ticket_internal_notes_ticket
                ON ticket_internal_notes(ticket_id, created_at DESC);
\x20\x20\x20\x20\x20\x20\x20\x20\x20\x20\x20\x20
            CREATE TABLE IF NOT EXISTS mod_cases (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                target_name TEXT,
                action TEXT NOT NULL,
                reason TEXT NOT NULL,
                proof TEXT DEFAULT '',
                expires_at TEXT,
                actor_id TEXT NOT NULL,
                actor_name TEXT,
                created_at TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                dm_sent INTEGER DEFAULT 0,
                closed_at TEXT,
                closed_by TEXT,
                close_note TEXT DEFAULT '',
                reason_template_id TEXT,
                reason_template_version INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_mod_cases_target ON mod_cases(target_id, created_at);

            CREATE TABLE IF NOT EXISTS mod_case_appeals (
                case_id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                submitted_at TEXT NOT NULL,
                deadline_at TEXT NOT NULL,
                reviewed_by_id TEXT,
                reviewed_by_name TEXT,
                reviewed_at TEXT,
                decision_note TEXT DEFAULT '',
                FOREIGN KEY(case_id) REFERENCES mod_cases(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_mod_case_appeals_guild_status
                ON mod_case_appeals(guild_id, status, submitted_at DESC);

            CREATE TABLE IF NOT EXISTS mod_reason_templates (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                action TEXT NOT NULL,
                current_version INTEGER NOT NULL,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                archived_at TEXT,
                archived_by_id TEXT,
                archived_by_name TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_mod_reason_templates_guild_action
                ON mod_reason_templates(guild_id, action, archived_at);

"""
