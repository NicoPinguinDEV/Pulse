"""SQLite definitions for core storage."""

SQL = """            CREATE TABLE IF NOT EXISTS training_questions (
                id TEXT PRIMARY KEY,
                training_id TEXT NOT NULL,
                question TEXT NOT NULL,
                options_json TEXT NOT NULL,
                answer_index INTEGER NOT NULL,
                position INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS training_attempts (
                id TEXT PRIMARY KEY,
                training_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                score INTEGER NOT NULL,
                passed INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS training_feedback (
                training_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                feedback TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(training_id,user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_training_feedback_training
                ON training_feedback(training_id, rating, updated_at DESC);

            CREATE TABLE IF NOT EXISTS dashboard_saved_views (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                page TEXT NOT NULL,
                name TEXT NOT NULL,
                query TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_dashboard_saved_views_name
                ON dashboard_saved_views(user_id, page, name COLLATE NOCASE);

            CREATE TABLE IF NOT EXISTS team_dev_goals (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                due TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open',
                actor_id TEXT NOT NULL DEFAULT '',
                actor_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_team_dev_goals_user ON team_dev_goals(user_id, status);
            CREATE TABLE IF NOT EXISTS ops_error_groups (
                sig TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                sample TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS idx_ops_error_groups_last ON ops_error_groups(last_seen DESC);

            CREATE TABLE IF NOT EXISTS ops_resource_samples (
                at TEXT PRIMARY KEY,
                container_mb REAL,
                process_mb REAL,
                cpu_pct REAL,
                disk_free_mb REAL,
                threads INTEGER
            );

            CREATE TABLE IF NOT EXISTS wiki_required_reads (
                page_id TEXT PRIMARY KEY,
                set_by_id TEXT NOT NULL DEFAULT '',
                set_by_name TEXT NOT NULL DEFAULT '',
                set_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS wiki_version_reviews (
                page_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                status TEXT NOT NULL,
                requester_id TEXT NOT NULL DEFAULT '',
                requester_name TEXT NOT NULL DEFAULT '',
                requested_at TEXT NOT NULL DEFAULT '',
                reviewer_id TEXT NOT NULL DEFAULT '',
                reviewer_name TEXT NOT NULL DEFAULT '',
                comment TEXT NOT NULL DEFAULT '',
                decided_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (page_id, version)
            );
            CREATE TABLE IF NOT EXISTS social_publications (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL DEFAULT '',
                source_name TEXT NOT NULL DEFAULT '',
                platform TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                url TEXT NOT NULL DEFAULT '',
                announced_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_social_publications_at ON social_publications(announced_at DESC);
            CREATE TABLE IF NOT EXISTS training_answers (
                attempt_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                chosen_index INTEGER NOT NULL,
                correct INTEGER NOT NULL,
                PRIMARY KEY (attempt_id, question_id)
            );
            CREATE INDEX IF NOT EXISTS idx_training_answers_question ON training_answers(question_id);
            CREATE TABLE IF NOT EXISTS meeting_sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                scheduled_at TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'planned',
                facilitator_id TEXT NOT NULL DEFAULT '',
                facilitator_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                closed_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS meeting_agenda (
                meeting_id TEXT NOT NULL,
                pos INTEGER NOT NULL,
                title TEXT NOT NULL,
                PRIMARY KEY (meeting_id, pos)
            );
            CREATE TABLE IF NOT EXISTS meeting_participants (
                meeting_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL DEFAULT '',
                attendance TEXT NOT NULL DEFAULT 'invited',
                PRIMARY KEY (meeting_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS meeting_decisions (
                id TEXT PRIMARY KEY,
                meeting_id TEXT NOT NULL,
                text TEXT NOT NULL,
                task_id TEXT NOT NULL DEFAULT '',
                actor_id TEXT NOT NULL DEFAULT '',
                actor_name TEXT NOT NULL DEFAULT '',
                decided_at TEXT NOT NULL
            );
"""
