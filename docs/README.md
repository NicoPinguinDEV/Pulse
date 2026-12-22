# Pulse – Dokumentationsindex

Willkommen in der technischen Dokumentation von Pulse. Diese Seite ist der zentrale Einstieg in die Unterlagen unter `docs/`.

> **Hinweis zum Dokumentationsstand:** Die Dokumente wurden zu unterschiedlichen Zeitpunkten erstellt. Prüfe vor einer technischen oder betrieblichen Entscheidung immer den jeweiligen Stand, den angegebenen Basis-Commit und den aktuellen Code. Roadmaps und Backlogs sind keine Bestätigung, dass alle darin genannten Punkte bereits umgesetzt sind.

## Schnellzugriff

| Gesuchte Information | Einstieg |
| --- | --- |
| Pulse verstehen und starten | [Projekt-README](../README.md) |
| Technische Architektur | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Repository und Module | [REPOSITORY_STRUKTUR.md](REPOSITORY_STRUKTUR.md) |
| Konfiguration und laufender Betrieb | [BETRIEB.md](BETRIEB.md) |
| Serverinstallation und Deployment | [VPS_DEPLOYMENT.md](../VPS_DEPLOYMENT.md) |
| Sicherheitskonzept und Schutzmaßnahmen | [SECURITY_HARDENING.md](SECURITY_HARDENING.md) |
| GitHub-CI und Merge-/Deployment-Gates | [GITHUB_QUALITY_GATES.md](GITHUB_QUALITY_GATES.md) |
| Release-, Versions- und Changelog-Prozess | [GITHUB_RELEASE_PROCESS.md](GITHUB_RELEASE_PROCESS.md) |
| Release-, Versions- und Changelog-Prozess | [GITHUB_RELEASE_PROCESS.md](GITHUB_RELEASE_PROCESS.md) |

## 1. Produkt und Funktionen

- [GitHub-Repositoryprofil](REPOSITORY_PROFIL.md) – vorbereitete Kurzbeschreibung, Topics und Schritte zum Setzen des Social-Preview-Banners.
- [Projektbereiche](PROJEKTBEREICHE.md) – einheitliche Kurzbeschreibungen der zentralen Pulse-Bereiche für Repository, Dokumentation und Projektkommunikation.
- [Funktionskatalog](FUNKTIONEN.md) – ausführlichere Erklärungen der Dashboard-, Team-, Recruiting-, Support-, Moderations- und Betriebsfunktionen.
- [Feature-Audit 177](PULSE_FEATURE_AUDIT_177.md) – Funktionsinventar und Prüfbasis.
- [Implementierungsfortschritt 177](PULSE_177_IMPLEMENTATION_PROGRESS.md) – dokumentierter Fortschritt zum jeweiligen Stand.
- [Mobiles Dashboard](MOBILE_DASHBOARD.md) – mobiler Einstieg, PWA-Verhalten und Grenzen des Offline-Modus.
- [Teamrollenmodell](TEAMROLLENMODELL.md) – Rollen- und Rangmodell.
- [Routenübersicht](ROUTEN.md) – dokumentierte Web-Routen.
- [Support Assistant Setup](guides/SUPPORT_ASSISTANT_SETUP.md) – Einrichtung des Support-Assistenten.
- [Roblox-Teamnamensliste](ROBLOX_TEAM_ROSTER.md) – Registrierung, Rollen-Synchronisierung und IC-Rechte-Status.

## 2. Architektur und Entwicklung

- [Architektur und technische Leitlinien](ARCHITECTURE.md) – Schichten, Abhängigkeitsrichtung und Kompatibilitätsregeln.
- [Architektur – deutsch](ARCHITEKTUR.md) – ergänzende deutschsprachige Architekturunterlagen.
- [Repository-Struktur](REPOSITORY_STRUKTUR.md) – Verantwortlichkeiten der wichtigsten Ordner und Module.
- [Web-Architektur](WEB_ARCHITECTURE.md) – Aufbau des Webbereichs.
- [Architektur-Refactoring-Audit](ARCHITEKTUR_REFAKTOR_AUDIT.md) – dokumentierte Refactoring-Prüfung.
- [Architektur-Refactoring-Fortschritt](ARCHITEKTUR_REFAKTOR_FORTSCHRITT.md) – Fortschrittsstand der Modularisierung.

## 3. Betrieb, Hosting und Wiederherstellung

- [Betriebshandbuch](BETRIEB.md) – Start, Healthchecks, Logs, Backups und Rollback.
- [VPS Deployment](../VPS_DEPLOYMENT.md) – Einrichtung und Betrieb auf einem eigenen Server.
- [Notfallhandbuch](PULSE_NOTFALLHANDBUCH.md) – Vorgehen bei kritischen Betriebsproblemen.
- [Backup-Recovery und IP-Audit](BACKUP_RECOVERY_AND_IP_AUDIT.md) – freiwillige Recovery-Freigabe und Dashboard-IP-Protokoll.
- [Datenlandkarte](DATENLANDKARTE.md) – Übersicht über persistente Daten und bekannte Schreibstellen.
- [Server Control Center](SERVER_CONTROL_CENTER.md) – dokumentierte Verwaltungs- und Kontrollfunktionen.

## 4. Sicherheit, Datenschutz und Qualität

- [Security Hardening](SECURITY_HARDENING.md) – Sicherheitsarchitektur und Bedrohungsmodell.
- [Compliance-Baseline](COMPLIANCE_BASELINE.md) – dokumentierte Datenschutz- und Compliance-Ausgangsbasis.
- [GitHub Quality Gates](GITHUB_QUALITY_GATES.md) – CI-Prüfkette und Regeln für den Zielbranch.
- [Backup-Recovery und IP-Audit](BACKUP_RECOVERY_AND_IP_AUDIT.md) – Datenzugriffe, Freigaben und Aufbewahrungshinweise.
- [Security-Dokumente](security/) – ergänzende Sicherheitsunterlagen.
- [Audit-Berichte](audits/) – technische Prüfberichte und Befunde.

## 5. GitHub-Projektverwaltung und Releases

- [Release- und Versionsprozess](GITHUB_RELEASE_PROCESS.md) – Conventional PR-Titel, Labels, automatische Issue-Zuordnung, Meilensteine und Draft-Releases.
- [Quality Gates](GITHUB_QUALITY_GATES.md) – verpflichtende CI-Prüfungen und Grenzen der aktuellen Ruleset-Konfiguration.

## 6. Planung und Weiterentwicklung

- [Roadmap 2.0](PULSE_ROADMAP_2_0.md) – strategische Entwicklungsplanung.
- [Roadmap 3.0](PULSE_ROADMAP_3_0.md) – Vorschlag und priorisiertes Backlog; nicht als bereits implementierter Funktionsumfang zu verstehen.
- [Masterplan für 177 Funktionen](PULSE_177_MASTERPLAN.md) – Planungs- und Nachweisstruktur.
- [Innovations-Roadmap](PULSE_INNOVATION_ROADMAP.md) – Sammlung strategischer Produktideen.
- [Verbesserungsplan](VERBESSERUNGSPLAN.md) – dokumentierte Aufgaben und offene Punkte.

## 7. Phasenberichte und historische Nachweise

Dateien mit Namen wie `PHASE*_BERICHT.md`, `PHASE*_PLAN.md` oder `PHASE*_REVIEW.md` dokumentieren einzelne Arbeits- und Prüfzeitpunkte. Sie sind als historische Nachweise gedacht. Ein dort als offen, geplant oder abgeschlossen bezeichneter Punkt kann durch spätere Commits überholt sein.

- [Alle Phasen- und Auditunterlagen](.) – Übersicht der vorhandenen Dokumente.
- [Audit-Verzeichnis](audits/) – vertiefende Prüfungen.
- [Security-Verzeichnis](security/) – zusätzliche Sicherheitsdokumentation.

## Dokumentationsregeln

1. **Fakten und Planung trennen:** Implementierte Funktionen, geplante Funktionen und offene Befunde müssen klar unterscheidbar bleiben.
2. **Stände nennen:** Prüfberichte sollen Datum und Basis-Commit nennen, wenn sie sich auf einen konkreten Repository-Stand beziehen.
3. **Keine Geheimnisse dokumentieren:** Tokens, private Schlüssel, Session-Geheimnisse, echte Zugangsdaten und produktive personenbezogene Daten gehören nicht in Dokumentationsdateien.
4. **Auf aktuelle Quellen verweisen:** Bei Änderungen an Abläufen die überholten Anleitungen aktualisieren oder als historisch markieren.
5. **Klein und nachvollziehbar bleiben:** Dokumentation soll den Code erklären und nicht unbelegte Eigenschaften versprechen.
