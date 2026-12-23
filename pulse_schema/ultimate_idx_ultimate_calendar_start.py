"""SQLite definitions for ultimate storage."""

SQL = """            CREATE INDEX IF NOT EXISTS idx_ultimate_calendar_start
                ON ultimate_calendar(start_at);
            CREATE TABLE IF NOT EXISTS ultimate_calendar_rsvps(
                event_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                response TEXT NOT NULL CHECK(response IN ('going','declined')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(event_id,user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_ultimate_calendar_rsvps_event
                ON ultimate_calendar_rsvps(event_id,response,display_name);
            CREATE TABLE IF NOT EXISTS ultimate_awards(
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                icon TEXT DEFAULT '🏆',
                period TEXT DEFAULT '',
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_certificates(
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                score INTEGER DEFAULT 0,
                issuer_id TEXT NOT NULL,
                issuer_name TEXT NOT NULL,
                issued_at TEXT NOT NULL,
                valid_until TEXT
            );
            CREATE TABLE IF NOT EXISTS ultimate_automations(
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                trigger_type TEXT NOT NULL,
                interval_minutes INTEGER DEFAULT 1440,
                action_type TEXT NOT NULL,
                action_payload TEXT DEFAULT '{}',
                enabled INTEGER DEFAULT 1,
                next_run_at TEXT NOT NULL,
                last_run_at TEXT,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_automation_runs(
                id TEXT PRIMARY KEY,
                automation_id TEXT NOT NULL,
                status TEXT NOT NULL,
                result TEXT DEFAULT '',
                started_at TEXT NOT NULL,
                finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS ultimate_settings(
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_api_keys(
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                token_hash TEXT UNIQUE NOT NULL,
                created_by_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revoked_at TEXT
            );
            """
