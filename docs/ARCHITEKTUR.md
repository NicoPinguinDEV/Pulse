# Pulse TeamOS – Architekturübersicht

**Geprüfter Stand:** 14.12.2026 · Branch `main` · Commit `ce021d488274c06b90a15196935515a08bee7c2f` · Produktversion `7.17.0`

Dieses Dokument beschreibt die tatsächlich vorhandene Architektur des geprüften Commits. Es ist keine Behauptung, dass alle Bereiche bereits vollständig entkoppelt oder auf dem Live-Discord manuell abgenommen sind. Die Web-Aufteilung ist zusätzlich in [WEB_ARCHITECTURE.md](WEB_ARCHITECTURE.md), die Laufzeitdaten in [DATENLANDKARTE.md](DATENLANDKARTE.md) und die aktiven HTTP-Routen in [ROUTEN.md](ROUTEN.md) dokumentiert.

## 1. Laufzeit und Prozessgrenzen

Bot und Dashboard laufen derzeit bewusst in **einem Python-Prozess**. `main.py` initialisiert Umgebung und Datenverzeichnis, startet den discord.py-Bot und startet danach Uvicorn mit der FastAPI-App aus `webserver.py`.

```mermaid
flowchart TD
    Discord[Discord Gateway / REST] <--> Bot[main.py · CustomBot]
    Browser[Team-Dashboard im Browser] --> Proxy[HTTPS-Reverse-Proxy · optional]
    Proxy --> HTTP[Uvicorn]
    Bot --> Cogs[cogs/* · Discord-Integrationen]
    Bot --> WebApp[FastAPI-App]
    HTTP --> WebApp
    WebApp --> Root[webserver.py · Kompositionspunkt und Laufzeitdienste]
    Root --> Domains[pulse_web/* · Web-Domänen]
    Root --> Layers[pulse_features / pulse_pro / pulse_ultimate / pulse_next]
    Layers --> Suite[cogs/pulse_suite.py · TeamOS-Suite]
    Cogs --> Services[pulse_* · gemeinsame Fachservices]
    Domains --> Services
    Services --> DB[pulse_db.py und ältere SQLite-Stores]
    DB --> Data[(PULSE_DATA_DIR)]
```

### Startreihenfolge

1. `prepare_process()` lädt die Konfiguration, prüft das Datenverzeichnis, legt benötigte Laufzeitordner an und validiert Umgebungsvariablen, bevor laufzeitabhängige Module importiert werden.
2. `CustomBot.setup_hook()` übergibt die Bot-Instanz an die FastAPI-App und lädt die Python-Erweiterungen aus `cogs/`. Fehlgeschlagene Cogs werden separat erfasst.
3. Der Slash-Command-Baum wird gruppiert, auf Sichtbarkeit und Discord-Grenzwerte geprüft und nur bei Bedarf synchronisiert.
4. Die Pulse-Ultimate-Automation wird gestartet; anschließend startet Uvicorn als Hintergrundtask.
5. Beim Herunterfahren werden Dashboard, Hintergrundjobs und Discord-Bot kontrolliert beendet.

Ein erfolgreicher HTTP-Healthcheck allein beweist nicht, dass jeder Cog oder jeder fachliche Ablauf funktioniert. Dafür sind zusätzlich Systemstatus, Logs und die Regressionstests maßgeblich.

## 2. Web-Dashboard

`webserver.py` bleibt der stabile Import- und Kompositionspunkt. Dort liegen weiterhin zentrale Laufzeitdienste wie FastAPI-App, Lifespan, Konfiguration, Sessions, Autorisierung, Team-Schutzlogik und gemeinsam genutzte Helfer.

Die Web-Routen liegen nach Verantwortungsbereich in `pulse_web/`:

| Modul | Verantwortungsbereich |
|---|---|
| `ui.py` | Layout, gemeinsame Seitenbausteine, Health-/Live-Konsole |
| `dashboard.py` | Einstieg, OAuth, Dashboard, Schichten und Aktivitätsübersicht |
| `tickets.py` | Ticket-Verwaltung, Moderationsfälle und Checklisten |
| `team.py` | Teamliste, Mitgliederdetails, Besprechungen und Abmeldungen |
| `applications.py` | Öffentliches Bewerbungsportal, Bewerbungen und Interviews |
| `backups.py` | Discord-Backups, Komplett-Backups und Wiederherstellung |
| `administration.py` | Einrichtungsassistent, Sicherheit und Einstellungen |

**Wichtige Übergangslösung:** `pulse_web._compat` führt die extrahierten Handler derzeit in der globalen Namespace von `webserver.py` aus. Dadurch bleiben dynamische Laufzeitbindungen und bestehende Imports kompatibel. Die Quelldateien sind fachlich getrennt, die Handler sind aber noch nicht vollständig unabhängig. Neue Abhängigkeiten sollen explizit übergeben oder importiert werden; die globale Brücke wird erst nach gezielten Regressionstests schrittweise abgebaut.

Die Reihenfolge der Domain-Module ist relevant: FastAPI kann bei überlappenden Routen den zuerst registrierten Handler verwenden. Vor Routenänderungen deshalb `docs/ROUTEN.md` und `docs/routen_snapshot.json` prüfen und den Snapshot mit `python tools/route_map.py` aktualisieren.

## 3. Bot, Fachservices und Funktionsschichten

- **`cogs/`:** Discord-nahe Integrationen, Events, Slash-Commands, Views und Hintergrundschleifen, zum Beispiel Tickets, Voice-Support, Moderation, AutoMod, Anti-Nuke und Dienst.
- **`pulse_*.py`:** Wiederverwendbare Fachlogik für Berechtigungen, Sitzungen, Sicherheit, Tickets, Schichten, Bewerbungen, Workflows, Datenhaltung, Benachrichtigungen und Systembetrieb.
- **`pulse_shared/services/`:** Gemeinsam genutzte, framework-unabhängige Fachservices für Ankündigungen, Schulungszuweisungen und Wiki-Versionierung. Laufzeitabhängigkeiten wie Datenbankverbindung, ID-Generator und Uhr werden injiziert.
- **`pulse_shared/utils/`:** Gemeinsam genutzte, framework-unabhängige Hilfslogik für Zeit, Schichtregeln und -erinnerungen, Personalprognosen, Bewerbungs-Dublettenhinweise, Voice-Support-Zeitfenster, Rollen-/Nickname-Normalisierung, Social-URLs und weitere Utilities. Die bisherigen Root-Importnamen bleiben als Modul-Aliase erhalten.
- **`pulse_shared/services/scheduled_announcements.py`:** Eigenständiger Persistenzdienst für geplante Ankündigungen. `pulse_db.py` stellt die bisherigen Funktionssignaturen als Kompatibilitätsfassade bereit und injiziert Datenbankverbindung, ID-Generator und UTC-Uhr.
- **`pulse_shared/services/training_assignments.py`:** Gemeinsame Persistenzlogik für Schulungszuweisungen; Discord-Cog und Dashboard verwenden dieselbe Fachlogik.
- **`pulse_shared/services/wiki.py`:** Wiki-Seiten und unveränderliche Versionshistorie als injizierbarer `WikiStore`; die bisherigen `pulse_db`-Funktionen bleiben als Fassade verfügbar.
- **Funktionsschichten:** `pulse_features.py`, `pulse_pro.py`, `pulse_ultimate.py`, `pulse_next.py` und die TeamOS-Suite ergänzen bzw. ersetzen Teile der Dashboard-Routen. Die tatsächliche aktive Route ist maßgeblich, nicht allein der Dateiname oder die erste gefundene Funktionsdefinition.
- **`pulse_command_*.py`:** Aufbau, Hilfe, Sichtbarkeit, Fehlerbehandlung und Synchronisierung des Discord-Command-Baums.

Die Funktionsschichten sind historisch gewachsen. Besonders `pulse_pro.py`, `pulse_ultimate.py`, `cogs/pulse_suite.py` und `pulse_db.py` enthalten noch mehrere fachliche Verantwortlichkeiten und sind Kandidaten für spätere, schrittweise Aufteilungen. Vor einer Aufteilung müssen Aufrufer, Registrierungsreihenfolge, Berechtigungen, Datenformate und vorhandene Tests inventarisiert werden.

## 4. Persistenz und Laufzeitdaten

- `pulse_db.py` kapselt weiterhin die zentrale SQLite-Verbindung, das Schema und die öffentlichen Datenbankfunktionen. Geplante Ankündigungen liegen in `pulse_shared/services/scheduled_announcements.py`; Wiki-Seiten und unveränderliche Versionshistorie liegen in `pulse_shared/services/wiki.py`. Die bisherigen `pulse_db`-Funktionen bleiben als Kompatibilitätsfassade bestehen.
- Ältere Cogs besitzen teilweise weiterhin eigene SQLite-Dateien. Diese Datenbestände werden nicht allein durch eine Code-Aufteilung automatisch zusammengeführt.
- Zusätzlich bestehen JSON-basierte Laufzeitdaten und dateibasierte Inhalte wie Uploads, Anhänge, Transkripte, Backups und Logs.
- `pulse_paths.py` stellt den konfigurierten Datenpfad bereit. In Produktion liegen Laufzeitdaten unter `PULSE_DATA_DIR=/data`; der Anwendungscode liegt schreibgeschützt unter `/app`.
- Die verbindliche Übersicht der Datenbestände und Eigentümer ist [DATENLANDKARTE.md](DATENLANDKARTE.md).

**Datenregel:** Keine Datei, Tabelle, Spalte oder JSON-Struktur darf bei einem Refactoring still entfernt, umbenannt oder inkompatibel migriert werden. Schemaänderungen benötigen eine rückwärtskompatible Migration, Sicherung, Integritätsprüfung und Regressionstests. Produktivdaten sind keine Testdaten.

## 5. Sicherheit und Autorisierung

- Dashboard-Zugriffe werden serverseitig authentifiziert und autorisiert. Standard ist **Deny by default**; das Ausblenden eines Buttons ersetzt keine Rechteprüfung.
- Discord-Aktionen benötigen sowohl die passende Pulse-Berechtigung als auch die Discord-Rechte und eine gültige Rollenhierarchie.
- Sessions, CSRF-/Origin-Prüfungen, Sicherheitsheader, Rate-Limits und sichere Dateipfade sind zentrale Sicherheitsgrenzen.
- AutoMod, Anti-Nuke und Automationen dürfen nicht durch ein Refactoring unbemerkt scharfgeschaltet oder in ihrer Wirkung verändert werden.
- Secrets, `.env`, Session-Schlüssel, Teamakten und Laufzeitdaten gehören weder in Git noch in CI-Artefakte oder Debug-Ausgaben.

Details und Bedrohungsmodell: [SECURITY_HARDENING.md](SECURITY_HARDENING.md).

## 6. Betrieb und Deployment

- Das Produktionsimage verwendet die Python-Version aus der `FROM`-Zeile des `Dockerfile` (im geprüften Stand Python 3.15); CI prüft zusätzlich Python 3.14.
- Der Container läuft als unprivilegierter Benutzer, mit schreibgeschütztem Root-Dateisystem, verworfenen Linux-Capabilities und einem begrenzten RAM-/Swap-Budget.
- Das Datenverzeichnis wird separat eingebunden und bleibt über Image-Neubauten hinweg erhalten.
- Deployments sind ein eigener, kontrollierter Vorgang. Ein Code-Refactoring führt nicht automatisch zu einem VPS-Deploy oder einer Discord-Aktion.
- Der Deploy-Workflow prüft den konkreten Commit und verlangt erfolgreiche Qualitäts-/Sicherheitsprüfungen. Automatisches Deployment ist nur bei ausdrücklich gesetztem `PULSE_AUTO_DEPLOY=true` vorgesehen.

Betriebsabläufe und Notfallverfahren: [BETRIEB.md](BETRIEB.md) und [PULSE_NOTFALLHANDBUCH.md](PULSE_NOTFALLHANDBUCH.md).

## 7. Qualitätssicherung

Die vorhandenen GitHub-Prüfungen decken unter anderem folgende Bereiche ab:

1. Ruff-Linting für die in `ruff.toml` freigegebenen Dateien und Python-Compile-Prüfung.
2. Feature-Smoke- und Unittest-Regressionstests.
3. Tests mit der Python-Version des Produktionsimages.
4. Dashboard-E2E-Tests mit lokalem Fake-Login, wenn relevante Pfade geändert wurden.
5. Docker-/Compose-Prüfung, Dependency-Audit und Secret-Scan.
6. Separate Sicherheits-/Coverage-Prüfung.

Ein grüner CI-Lauf ist ein notwendiger Qualitätsnachweis, ersetzt aber keine manuelle Prüfung kritischer Abläufe auf einer isolierten Testumgebung. Live-Discord und Produktionsdaten dürfen nicht in normale CI-Tests eingebunden werden.

## 8. Verbindliche Architekturregeln

- Kein produktives Python-Modul darf 4.500 Zeilen überschreiten. Die Grenze wird durch `tests/test_architecture_budget.py` geprüft. Sie ist eine Obergrenze, kein Zielwert.
- Web-Domain-Module in `pulse_web/` bleiben unter 2.500 Zeilen; die bestehende Web-Modulprüfung sichert diese Grenze zusätzlich ab.
- Neue Module erhalten eine klare fachliche Verantwortung. Code nur zu verschieben, um eine Zeilengrenze zu umgehen, gilt nicht als Modularisierung.
- Fachlogik gehört in wiederverwendbare Services, Datenzugriff in klar definierte Repositories; Discord- und HTTP-Handler sollen diese Logik aufrufen, nicht duplizieren.
- Neue Abhängigkeiten zwischen Modulen sollen explizit sein. Keine weiteren versteckten globalen Bindungen oder zirkulären Imports einführen.
- Änderungen an Routen, Slash-Commands, Berechtigungen, `custom_id`, JSON-Keys oder Datenbankschemas müssen Kompatibilitätstests mitführen.
- Ein Refactoring wird in kleinen, überprüfbaren Pull Requests durchgeführt. Keine Big-Bang-Umschreibung, keine Massenformatierung und kein Deployment ohne ausdrücklichen Auftrag.

## 9. Nächste technische Schulden

1. Die gemeinsame Namespace-Brücke in `pulse_web._compat` schrittweise durch explizite Abhängigkeiten ersetzen.
2. `pulse_pro.py`, `pulse_ultimate.py` und `cogs/pulse_suite.py` nach fachlichen Domänen aufteilen, ohne Routen- oder Command-Verhalten zu ändern.
3. `pulse_db.py` nach Datenverantwortlichkeiten strukturieren, bevor einzelne Stores oder Schemas verändert werden.
4. Ruff und Type Checking dateiweise auf weitere Bestandsmodule ausweiten; bestehende Befunde nicht durch pauschale Unterdrückungen verdecken.
5. Die Architektur- und Betriebsdokumentation bei jeder strukturellen Änderung zusammen mit Code und Tests aktualisieren.
