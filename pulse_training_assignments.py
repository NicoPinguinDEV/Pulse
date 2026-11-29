"""Shared application service for training-assignment completion.

This module is deliberately independent of Discord Cogs and FastAPI routes.
Both integrations can update the existing suite training-assignment ledger
without depending on each other's presentation layer.
"""
from pathlib import Path

import pulse_paths
import pulse_sqlite


DB_PATH = str(pulse_paths.data_path("pulse_suite.db"))


def mark_training_assignment_result(
    training_id: object,
    user_id: object,
    passed: bool,
    *,
    db_path: str | Path | None = None,
) -> int:
    """Complete matching active assignments after a successful training attempt.

    Failed attempts are intentionally a no-op, and already-passed assignments
    are never downgraded by a later attempt. db_path is injectable for isolated
    tests and compatibility callers; production uses the existing pulse_suite.db
    file under PULSE_DATA_DIR.
    """
    if not passed:
        return 0

    database_path = Path(db_path) if db_path is not None else Path(DB_PATH)
    with pulse_sqlite.connect(database_path, timeout=3) as connection:
        connection.execute("PRAGMA busy_timeout=3000")
        result = connection.execute(
            "UPDATE suite_training_assignments SET status='passed' "
            "WHERE training_id=? AND user_id=? AND status='assigned'",
            (str(training_id), str(user_id)),
        )
        return max(0, int(result.rowcount))
