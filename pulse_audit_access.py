"""Access policy for shared audit views that also contain privacy records."""

_ADMIN_ONLY_PREFIXES = (
    "datenschutz", "datenauskunft", "datenbestand für datenschutz", "datenbereinigung",
    "ip-anmeldeprotokoll", "privacy ", "data subject request",
)


def can_view_action(action, perms) -> bool:
    """Recognize privacy actions in both existing audit stores, including legacy labels."""
    normalized = str(action or "").casefold().replace("_", " ").strip()
    return bool((perms or {}).get("is_admin")) or not normalized.startswith(_ADMIN_ONLY_PREFIXES)
