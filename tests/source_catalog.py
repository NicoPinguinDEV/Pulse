"""Source inventory for static checks spanning the legacy dashboard modules."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WARNING_MODULES = (
    "pulse_web/warning_rules.py",
    "pulse_web/warning_actions.py",
    "pulse_web/warning_cleanup.py",
    "pulse_web/warning_roles.py",
)
WEB_PARTS = {'tickets': ['tickets', 'tickets_configuration', 'tickets_panels', 'tickets_categories', 'tickets_evidence'], 'dashboard': ['dashboard', 'dashboard_overview', 'dashboard_melonly', 'dashboard_shifts'], 'backups': ['backups', 'backups_roles', 'backups_automation', 'backups_downloads'], 'applications': ['applications', 'applications_pages', 'applications_interviews'], 'team': ['team', 'team_voice', 'team_meetings']}

DOMAIN_MODULES = tuple(
    f"pulse_web/{part}.py"
    for name in ("ui", "dashboard", "tickets", "team", "applications", "backups",
                 "administration", "team_actions", "action_team", "action_applications",
                 "action_meetings", "action_settings", "action_dispatch")
    for part in WEB_PARTS.get(name, [name])
)


def web_source(path):
    """Read a web module in its logical, pre-extraction order for static checks."""
    name = Path(path).stem
    parts = WEB_PARTS.get(name, [name])
    source = "\n".join((ROOT / "pulse_web" / (part + ".py")).read_text(encoding="utf-8") for part in parts)
    return source.replace("ws.", "").replace("@router.", "@app.")


def dashboard_source():
    """Include extracted code in its original order for source-level checks."""
    parts = [web_source(path) for path in WARNING_MODULES]
    web = (ROOT / "webserver.py").read_text(encoding="utf-8")
    return web + "\n" + "\n".join(parts) + "\n" + "\n".join(
        web_source(path) for path in DOMAIN_MODULES
        if Path(path).stem not in {part for parts in WEB_PARTS.values() for part in parts[1:]}
    )


def component_source(name):
    """Read the entry point and the route modules it registers."""
    source = (ROOT / (name + ".py")).read_text(encoding="utf-8")
    folder = ROOT / (name + "_routes")
    if name == "pulse_pro":
        source += "\n" + (ROOT / "pulse_pro_styles.py").read_text(encoding="utf-8")
        source += "\n" + (ROOT / "pulse_pro_scripts.py").read_text(encoding="utf-8")
    return source + "".join("\n" + p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.py")))
