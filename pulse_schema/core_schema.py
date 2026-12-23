"""Preserve schema statement order for core storage."""

from .core_notifications import SQL as part_0
from .core_application_comm_journal import SQL as part_1
from .core_training_questions import SQL as part_2
from .core_ack_requirements import SQL as part_3
from .core_training_path_items import SQL as part_4
from .core_idx_events_created import SQL as part_5

SQL = (
    part_0,
    part_1,
    part_2,
    part_3,
    part_4,
    part_5,
)

SCHEMA_SQL = "".join(SQL)
