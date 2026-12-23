"""SQLite definitions for core storage."""

SQL = """            CREATE TABLE IF NOT EXISTS training_path_items (
                id TEXT PRIMARY KEY,
                path_id TEXT NOT NULL,
                training_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                UNIQUE(path_id,training_id),
                UNIQUE(path_id,position)
            );
            CREATE INDEX IF NOT EXISTS idx_training_path_items_path
                ON training_path_items(path_id,position);

            CREATE TABLE IF NOT EXISTS meetings_history (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                date_time TEXT NOT NULL,
                description TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                attendees_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_meeting_history_date ON meetings_history(date_time);

            CREATE TABLE IF NOT EXISTS calendar_events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                starts_at TEXT NOT NULL,
                ends_at TEXT,
                category TEXT DEFAULT 'event',
                location TEXT DEFAULT '',
                description TEXT DEFAULT '',
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_calendar_events_start ON calendar_events(starts_at);

            CREATE TABLE IF NOT EXISTS team_status (
                user_id TEXT PRIMARY KEY,
                user_name TEXT NOT NULL,
                status TEXT DEFAULT 'available',
                message TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS handover_notes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                priority TEXT DEFAULT 'normal',
                created_at TEXT NOT NULL,
                archived_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_handover_created ON handover_notes(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_handover_author ON handover_notes(author_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_handover_active ON handover_notes(archived_at, created_at DESC);

            CREATE TABLE IF NOT EXISTS shift_notes (
                id TEXT PRIMARY KEY,
                shift_event_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_shift_notes_user
                ON shift_notes(guild_id, user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_shift_notes_event
                ON shift_notes(shift_event_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS announcements (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                kind TEXT DEFAULT 'info',
                discord_message_id TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_announcements_created ON announcements(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_announcements_kind ON announcements(kind, created_at DESC);

            CREATE TABLE IF NOT EXISTS scheduled_announcements (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'info',
                author_id TEXT NOT NULL,
                author_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                scheduled_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                approved_by_id TEXT,
                approved_by_name TEXT,
                approved_at TEXT,
                publishing_at TEXT,
                published_at TEXT,
                discord_message_id TEXT,
                last_error TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_scheduled_announcements_due
                ON scheduled_announcements(status, scheduled_at);
            CREATE INDEX IF NOT EXISTS idx_scheduled_announcements_guild
                ON scheduled_announcements(guild_id, status, scheduled_at);

            CREATE TABLE IF NOT EXISTS promotion_requests (
                id TEXT PRIMARY KEY,
                target_user_id TEXT NOT NULL,
                target_user_name TEXT NOT NULL,
                current_role TEXT DEFAULT '',
                requested_role TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                decided_by_id TEXT,
                decided_by_name TEXT,
                decision_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                decided_at TEXT,
                requested_role_id TEXT,
                current_role_id TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_promotion_status ON promotion_requests(status, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_promotion_target ON promotion_requests(target_user_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS checkins (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                kind TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_checkins_user ON checkins(user_id, kind, created_at);

            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                target_type TEXT DEFAULT '',
                target_id TEXT DEFAULT '',
                actor_id TEXT DEFAULT '',
                actor_name TEXT DEFAULT '',
                payload_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );
"""
