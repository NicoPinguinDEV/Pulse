"""Register dashboard routers while retaining public endpoint identities."""


def register_domain_router(app, router):
    """Preserve direct route access for the existing route replacement logic."""
    for route in router.routes:
        endpoint = getattr(route, "endpoint", None)
        if endpoint is not None:
            endpoint.__module__ = "webserver"
    app.router.routes.extend(router.routes)


DOMAIN_MODULE_NAMES = {
    'pulse_web.tickets': 'pulse_web.tickets',
    'pulse_web.tickets_configuration': 'pulse_web.tickets',
    'pulse_web.tickets_panels': 'pulse_web.tickets',
    'pulse_web.tickets_categories': 'pulse_web.tickets',
    'pulse_web.tickets_evidence': 'pulse_web.tickets',
    'pulse_web.dashboard': 'pulse_web.dashboard',
    'pulse_web.dashboard_overview': 'pulse_web.dashboard',
    'pulse_web.dashboard_melonly': 'pulse_web.dashboard',
    'pulse_web.dashboard_shifts': 'pulse_web.dashboard',
    'pulse_web.backups': 'pulse_web.backups',
    'pulse_web.backups_roles': 'pulse_web.backups',
    'pulse_web.backups_automation': 'pulse_web.backups',
    'pulse_web.backups_downloads': 'pulse_web.backups',
    'pulse_web.applications': 'pulse_web.applications',
    'pulse_web.applications_pages': 'pulse_web.applications',
    'pulse_web.applications_interviews': 'pulse_web.applications',
    'pulse_web.team': 'pulse_web.team',
    'pulse_web.team_voice': 'pulse_web.team',
    'pulse_web.team_meetings': 'pulse_web.team',
}
