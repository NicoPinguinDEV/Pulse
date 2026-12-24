"""Load the synchronous data needed by the dashboard overview."""
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class DashboardOverview:
    shifts: dict
    applications: dict
    leaves: dict
    melonly_repository: Any
    log_count: int


def load_dashboard_overview(
    load_shifts: Callable,
    repository_factory: Callable,
    load_applications: Callable,
    load_leaves: Callable,
) -> DashboardOverview:
    """Load a single overview snapshot. Call from a worker thread in async routes."""
    shifts = load_shifts()
    repository = repository_factory()
    count = repository.count()
    applications = load_applications()
    leaves = load_leaves()
    return DashboardOverview(shifts, applications, leaves, repository, count)
