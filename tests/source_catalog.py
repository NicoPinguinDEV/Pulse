"""Source inventory for static checks spanning the legacy dashboard modules."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WARNING_MODULES = (
    "pulse_web/warning_rules.py",
    "pulse_web/warning_actions.py",
    "pulse_web/warning_cleanup.py",
    "pulse_web/warning_roles.py",
)
DOMAIN_MODULES = (
    "pulse_web/ui.py",
    "pulse_web/dashboard.py",
    "pulse_web/tickets.py",
    "pulse_web/team.py",
    "pulse_web/applications.py",
    "pulse_web/backups.py",
    "pulse_web/administration.py",
    "pulse_web/team_actions.py",
    "pulse_web/action_team.py",
    "pulse_web/action_applications.py",
    "pulse_web/action_meetings.py",
    "pulse_web/action_settings.py",
    "pulse_web/action_dispatch.py",
)


def dashboard_source():
    """Include extracted code in its original order for source-level checks."""
    parts = [(ROOT / path).read_text(encoding="utf-8") for path in WARNING_MODULES]
    web = (ROOT / "webserver.py").read_text(encoding="utf-8")
    marker = "# Load warning operations here to preserve legacy initialization and global bindings."
    web = web.replace(marker, "\n".join(parts) + "\n" + marker, 1)
    return web + "\n" + "\n".join((ROOT / path).read_text(encoding="utf-8") for path in DOMAIN_MODULES)

def component_source(name):
    """Read the entry point and the route modules it registers."""
    source = (ROOT / (name + ".py")).read_text(encoding="utf-8")
    folder = ROOT / (name + "_routes")
    if name == "pulse_pro":
        source += "\n" + (ROOT / "pulse_pro_styles.py").read_text(encoding="utf-8")
        source += "\n" + (ROOT / "pulse_pro_scripts.py").read_text(encoding="utf-8")
    return source + "".join("\n" + p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.py")))
