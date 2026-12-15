# Pulse – Repository-Struktur

Diese Übersicht beschreibt die beabsichtigte Ablage. Sie unterscheidet bewusst zwischen Laufzeitcode, Integrationen, gemeinsam genutzten Diensten, Betriebsdateien und Dokumentation.

## Einstieg und Laufzeit

| Pfad | Verantwortung |
|---|---|
| `main.py` | Prozessstart, Discord-Bot und Startkoordination |
| `webserver.py` | Stabiler FastAPI-Kompositionspunkt und bestehende Laufzeitbindungen |
| `pulse_pro.py`, `pulse_ultimate.py`, `pulse_next.py` | Größere Funktions-/Dashboard-Schichten; werden separat und schrittweise modularisiert |
| `pulse_db.py`, `pulse_sqlite.py`, `pulse_paths.py` | Datenzugriff, SQLite-Helfer und Laufzeitpfade |
| weitere Root-`pulse_*.py` | Bestehende Fachmodule und stabile Importpfade; nicht pauschal verschieben |

## Fachbereiche und Integrationen

| Ordner | Verantwortung |
|---|---|
| `cogs/` | Discord-Integrationen: Commands, Events, Views und Hintergrundjobs |
| `pulse_web/` | Web-Dashboard-Domänen und Routenregistrierung |
| `pulse_shared/utils/` | Framework-unabhängige Hilfslogik: Zeit, Schichtplanung, Personalprognosen, Bewerbungs-Dublettenprüfung, Rollen und weitere Utilities |
| `pulse_shared/services/` | Persistenzdienste für Ankündigungen, Schulungszuweisungen und Wiki-Versionen; Abhängigkeiten werden injiziert |
| `tests/` | Unit-, Regression-, Smoke-, Architektur- und E2E-Tests |

## Werkzeuge und Betrieb

| Ordner/Pfad | Verantwortung |
|---|---|
| `tools/` | Entwicklerwerkzeuge, Audits und CI-Hilfsprogramme |
| `scripts/` | Wartungs- und Migrationsskripte |
| `deploy/` | Deploy-, Rollback- und Host-Agent-Code |
| `systemd/` | Systemdienst- und Timer-Definitionen |
| `.github/` | Workflows, Issue-/PR-Vorlagen und Repository-Automation |
| `assets/`, `static/` | Statische Medien und Web-Ressourcen |
| `docs/` | Architektur, Betrieb, Sicherheit, Planung und Anleitungen |

## Bewusst im Repository-Stamm behalten

Einige Root-Dateien haben absichtlich einen stabilen Pfad:

- `Dockerfile`, `compose.yaml`, `requirements*.txt`, `requirements*.lock`, `ruff.toml`, `.env.example`: Standardpfade für Build, Deployment und Tools.
- `README.md`, `CHANGELOG.md`, `CLAUDE.md`: übliche Repository-Einstiegspunkte und Projektregeln.
- `VPS_DEPLOYMENT.md`: wird von Betriebsanleitungen und Deploy-/Recovery-Hinweisen referenziert.
- `support_knowledge.md`, `team_ki_vorlagen.md`: werden zur Laufzeit vom Support-Assistenten gelesen; die Root-Pfade sind konfigurierbare Defaults und Teil des bestehenden Betriebsvertrags.

## Kompatibilität beim Aufräumen

Die gemeinsamen Utilities liegen kanonisch unter `pulse_shared/utils/`. Die bisherigen Root-Importnamen wie `pulse_shift_utils` und `pulse_voice_support_utils` sind Modul-Aliase auf dieselben Python-Modulobjekte. Dadurch bleiben alte Imports, direkte Referenzen und Monkeypatches erhalten. Das gilt ebenso für `pulse_application_duplicates`, `pulse_shift_reminders`, `pulse_schedule_rules` und `pulse_staffing_forecast`.

Die gemeinsamen Persistenzdienste liegen kanonisch unter `pulse_shared/services/`. Die Root-Namen `pulse_scheduled_announcements` und `pulse_training_assignments` bleiben als Modul-Aliase auf dieselben Python-Modulobjekte erhalten. Der Wiki-Speicher wird über die bestehenden Funktionen in `pulse_db.py` angesprochen; deren Datenbankpfad und Signaturen bleiben stabil.

Weitere Root-Module werden nicht allein aus optischen Gründen verschoben. Vor jeder Migration sind mindestens zu prüfen:

1. alle statischen und dynamischen Importstellen sowie Tests/Monkeypatches;
2. `__file__`-/Pfadannahmen und zur Laufzeit gelesene Dateien;
3. Startreihenfolge, Modulidentität, Caches und globale Zustände;
4. Routen, Commands, Berechtigungen und externe Schnittstellen;
5. CI, Regressionen und Docker-/Compose-Start.

Das Ziel ist eine nachvollziehbare Struktur, nicht ein möglichst leerer Repository-Stamm. Die Root-Kompatibilitäts-Aliase bleiben bestehen, bis eine spätere, eigenständig geprüfte Schnittstellenmigration ausdrücklich sicher ist.
