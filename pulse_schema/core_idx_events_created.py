"""SQLite definitions for core storage."""

SQL = """            CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_events_target ON events(target_type, target_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_events_actor ON events(actor_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type, created_at DESC);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS team_safety_warn_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                target_id TEXT NOT NULL DEFAULT '',
                action TEXT NOT NULL,
                created_at REAL NOT NULL,
                details TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_team_safety_actor_time
                ON team_safety_warn_events(guild_id, actor_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_team_safety_actor_target
                ON team_safety_warn_events(guild_id, actor_id, target_id, created_at);

            CREATE TABLE IF NOT EXISTS team_safety_actor_state (
                guild_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                strike_count INTEGER NOT NULL DEFAULT 0,
                locked_until REAL NOT NULL DEFAULT 0,
                last_trigger_at REAL NOT NULL DEFAULT 0,
                lockout_attempts INTEGER NOT NULL DEFAULT 0,
                team_kicked_at REAL,
                last_reason TEXT DEFAULT '',
                updated_at REAL NOT NULL,
                PRIMARY KEY (guild_id, actor_id)
            );
            """
