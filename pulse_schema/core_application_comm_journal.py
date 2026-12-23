"""SQLite definitions for core storage."""

SQL = """            CREATE TABLE IF NOT EXISTS application_comm_journal (
                id TEXT PRIMARY KEY,
                app_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                at TEXT NOT NULL,
                channel TEXT NOT NULL,
                kind TEXT NOT NULL,
                outcome TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                actor_id TEXT NOT NULL DEFAULT '',
                actor_name TEXT NOT NULL DEFAULT '',
                template_ref TEXT NOT NULL DEFAULT '',
                text TEXT,
                text_sha256 TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL,
                UNIQUE (app_id, seq)
            );

            CREATE TABLE IF NOT EXISTS message_templates (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                scope TEXT NOT NULL DEFAULT '*',
                current_version INTEGER NOT NULL,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                archived_at TEXT,
                archived_by_id TEXT,
                archived_by_name TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_message_templates_lookup
                ON message_templates(guild_id, kind, scope, archived_at);

            CREATE TABLE IF NOT EXISTS message_template_versions (
                template_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (template_id, version),
                FOREIGN KEY (template_id) REFERENCES message_templates(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS mod_reason_template_versions (
                template_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (template_id, version),
                FOREIGN KEY (template_id) REFERENCES mod_reason_templates(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS ticket_links (
                ticket_id_a TEXT NOT NULL,
                ticket_id_b TEXT NOT NULL,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (ticket_id_a, ticket_id_b),
                CHECK (ticket_id_a < ticket_id_b),
                FOREIGN KEY (ticket_id_a) REFERENCES tickets(id) ON DELETE CASCADE,
                FOREIGN KEY (ticket_id_b) REFERENCES tickets(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_ticket_links_b ON ticket_links(ticket_id_b);

            CREATE TABLE IF NOT EXISTS voice_support_case_history (
                case_id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL DEFAULT '',
                assigned_staff_id TEXT,
                assigned_staff_name TEXT DEFAULT '',
                created_at TEXT,
                support_started_at TEXT,
                closed_at TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL DEFAULT 0,
                close_reason TEXT DEFAULT '',
                closed_by_id TEXT,
                closed_by_name TEXT DEFAULT '',
                outside_opening_hours INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_voice_support_history_staff_period
                ON voice_support_case_history(guild_id, assigned_staff_id, closed_at);


            CREATE TABLE IF NOT EXISTS wiki_pages (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS wiki_page_versions (
                version_id TEXT PRIMARY KEY,
                page_id TEXT NOT NULL,
                version_number INTEGER NOT NULL CHECK(version_number >= 1),
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                restored_from_version INTEGER,
                UNIQUE(page_id, version_number)
            );
            CREATE INDEX IF NOT EXISTS idx_wiki_page_versions_page
                ON wiki_page_versions(page_id, version_number DESC);

            CREATE TABLE IF NOT EXISTS achievements (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                icon TEXT DEFAULT '🏅',
                metric TEXT NOT NULL,
                target INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS achievement_progress (
                achievement_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                progress INTEGER DEFAULT 0,
                unlocked_at TEXT,
                PRIMARY KEY (achievement_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS trainings (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                passing_score INTEGER DEFAULT 80,
                time_limit_minutes INTEGER DEFAULT 20,
                published INTEGER DEFAULT 0,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

"""
