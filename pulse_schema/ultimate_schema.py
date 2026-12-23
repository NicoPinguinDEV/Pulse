"""Preserve schema statement order for ultimate storage."""

from .ultimate_ultimate_profiles import SQL as part_0
from .ultimate_idx_ultimate_calendar_start import SQL as part_1

SQL = (
    part_0,
    part_1,
)

SCHEMA_SQL = "".join(SQL)
