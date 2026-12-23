"""SQLite definitions for ultimate storage."""

SQL = """
            CREATE TABLE IF NOT EXISTS ultimate_profiles(
                user_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                bio TEXT DEFAULT '',
                internal_status TEXT DEFAULT 'available',
                internal_message TEXT DEFAULT '',
                rating INTEGER DEFAULT 80,
                probation_end TEXT,
                joined_team_at TEXT,
                archived_at TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_departments(
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                description TEXT DEFAULT '',
                color TEXT DEFAULT '#B94732',
                leader_id TEXT,
                active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_department_members(
                department_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT DEFAULT 'member',
                joined_at TEXT NOT NULL,
                PRIMARY KEY(department_id,user_id)
            );
            CREATE TABLE IF NOT EXISTS ultimate_cases(
                id TEXT PRIMARY KEY,
                case_no TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                category TEXT DEFAULT 'general',
                priority TEXT DEFAULT 'normal',
                status TEXT DEFAULT 'open',
                subject_type TEXT DEFAULT 'team',
                subject_id TEXT,
                subject_name TEXT DEFAULT '',
                description TEXT DEFAULT '',
                assignee_id TEXT,
                assignee_name TEXT DEFAULT '',
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                closed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_ultimate_cases_state
                ON ultimate_cases(status,priority,updated_at DESC);
            CREATE TABLE IF NOT EXISTS ultimate_case_events(
                id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_roblox_profiles(
                roblox_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL,
                avatar_url TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                status TEXT DEFAULT 'clear',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_case_players(
                case_id TEXT NOT NULL,
                roblox_id TEXT NOT NULL,
                relation TEXT DEFAULT 'subject',
                added_at TEXT NOT NULL,
                PRIMARY KEY(case_id,roblox_id)
            );
            CREATE TABLE IF NOT EXISTS ultimate_attachments(
                id TEXT PRIMARY KEY,
                owner_type TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                content_type TEXT DEFAULT 'application/octet-stream',
                size_bytes INTEGER DEFAULT 0,
                sha256 TEXT DEFAULT '',
                uploaded_by_id TEXT NOT NULL,
                uploaded_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ultimate_attach_owner
                ON ultimate_attachments(owner_type,owner_id,created_at DESC);
            CREATE TABLE IF NOT EXISTS ultimate_handovers(
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                priority TEXT DEFAULT 'normal',
                from_id TEXT NOT NULL,
                from_name TEXT NOT NULL,
                to_id TEXT,
                to_name TEXT DEFAULT '',
                status TEXT DEFAULT 'open',
                created_at TEXT NOT NULL,
                archived_at TEXT
            );
            CREATE TABLE IF NOT EXISTS ultimate_feedback(
                id TEXT PRIMARY KEY,
                category TEXT DEFAULT 'general',
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                anonymous INTEGER DEFAULT 0,
                author_id TEXT,
                author_name TEXT DEFAULT '',
                status TEXT DEFAULT 'new',
                manager_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ultimate_polls(
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                poll_type TEXT DEFAULT 'single',
                options_json TEXT NOT NULL,
                ends_at TEXT,
                anonymous INTEGER DEFAULT 0,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                active INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS ultimate_poll_votes(
                poll_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                option_index INTEGER NOT NULL,
                voted_at TEXT NOT NULL,
                PRIMARY KEY(poll_id,user_id,option_index)
            );
            CREATE TABLE IF NOT EXISTS ultimate_calendar(
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                kind TEXT DEFAULT 'event',
                start_at TEXT NOT NULL,
                end_at TEXT,
                description TEXT DEFAULT '',
                location TEXT DEFAULT '',
                member_id TEXT,
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
"""
