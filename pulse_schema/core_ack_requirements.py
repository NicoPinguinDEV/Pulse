"""SQLite definitions for core storage."""

SQL = """            CREATE TABLE IF NOT EXISTS ack_requirements (
                kind TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL DEFAULT '/bestaetigungen',
                required_by_id TEXT NOT NULL DEFAULT '',
                required_by_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                due_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (kind, subject_id)
            );
            CREATE TABLE IF NOT EXISTS ack_receipts (
                kind TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL DEFAULT '',
                at TEXT NOT NULL,
                PRIMARY KEY (kind, subject_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS wiki_read_acks (
                page_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL DEFAULT '',
                at TEXT NOT NULL,
                PRIMARY KEY (page_id, version, user_id)
            );

            CREATE TABLE IF NOT EXISTS case_closing_reports (
                case_id TEXT PRIMARY KEY,
                outcome TEXT NOT NULL,
                summary TEXT NOT NULL,
                measures TEXT NOT NULL DEFAULT '',
                lessons TEXT NOT NULL DEFAULT '',
                participants TEXT NOT NULL DEFAULT '',
                author_id TEXT NOT NULL DEFAULT '',
                author_name TEXT NOT NULL DEFAULT '',
                at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS privacy_requests (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT DEFAULT '',
                kind TEXT NOT NULL,
                details TEXT DEFAULT '',
                channel TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'received',
                received_at TEXT NOT NULL,
                due_at TEXT NOT NULL,
                extended_reason TEXT DEFAULT '',
                assignee_id TEXT,
                assignee_name TEXT DEFAULT '',
                resolution TEXT DEFAULT '',
                closed_at TEXT,
                closed_by_id TEXT,
                created_by_id TEXT,
                created_by_name TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_privacy_requests_guild_status ON privacy_requests(guild_id, status, due_at);
            CREATE INDEX IF NOT EXISTS idx_privacy_requests_user ON privacy_requests(guild_id, user_id);
            CREATE TABLE IF NOT EXISTS privacy_request_events (
                id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                actor_id TEXT DEFAULT '',
                actor_name TEXT DEFAULT '',
                action TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_privacy_request_events_request ON privacy_request_events(request_id, created_at);

            CREATE TABLE IF NOT EXISTS security_drills (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                actor_name TEXT,
                at TEXT NOT NULL,
                passed INTEGER NOT NULL,
                summary TEXT NOT NULL,
                checks_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_security_drills_guild ON security_drills(guild_id, at DESC);
            CREATE TABLE IF NOT EXISTS case_evidence (
                id TEXT PRIMARY KEY,
                case_ref TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                value TEXT NOT NULL,
                note TEXT DEFAULT '',
                added_by_id TEXT NOT NULL,
                added_by_name TEXT,
                added_at TEXT NOT NULL,
                removed_at TEXT,
                removed_by_id TEXT,
                removed_by_name TEXT,
                remove_reason TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_case_evidence_ref ON case_evidence(guild_id, case_ref, added_at);

            CREATE INDEX IF NOT EXISTS idx_training_attempts_user ON training_attempts(user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_training_attempts_training ON training_attempts(training_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS training_refresher_rules (
                training_id TEXT PRIMARY KEY,
                valid_days INTEGER NOT NULL,
                warn_days INTEGER NOT NULL,
                updated_by_id TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS training_certificates (
                id TEXT PRIMARY KEY,
                attempt_id TEXT NOT NULL UNIQUE,
                training_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                title TEXT NOT NULL,
                score INTEGER NOT NULL,
                issued_at TEXT NOT NULL,
                valid_until TEXT,
                verify_code TEXT NOT NULL UNIQUE,
                superseded_by TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_training_certificates_user ON training_certificates(user_id, issued_at DESC);
            CREATE TABLE IF NOT EXISTS training_certificate_notices (
                certificate_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                PRIMARY KEY (certificate_id, kind)
            );

            CREATE TABLE IF NOT EXISTS training_paths (
                id TEXT PRIMARY KEY,
                role_id TEXT NOT NULL UNIQUE,
                role_name TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                created_by_id TEXT NOT NULL,
                created_by_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
"""
