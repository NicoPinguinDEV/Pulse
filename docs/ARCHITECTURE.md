# Pulse – Architektur und technische Leitlinien

**Geltungsstand:** `main` @ `c4d884b7` (15.12.2026)  
**Ziel:** ein wartbarer modularer Monolith mit klaren Grenzen, ohne bestehende Discord-, Web- oder Datenverträge zu brechen.

## 1. Architektur heute

Pulse ist bewusst ein gemeinsamer Prozess für Discord-Bot und FastAPI-Dashboard. Es ist kein Microservice-System. Die folgenden Bereiche sind fachlich unterscheidbar, aber nicht überall bereits vollständig voneinander entkoppelt.

| Bereich | Aktuelle Verantwortung | Wichtige Grenze |
|---|---|---|
| `main.py` | Prozessstart, Bot-Lifecycle, Extension- und Webserver-Start | Kein Import-Side-Effect und sauberer Shutdown |
| `webserver.py` | FastAPI-Kompositionswurzel, Laufzeitdienste und Legacy-Kompatibilität | Bestehende Route-Reihenfolge und öffentliche Exporte erhalten |
| `pulse_web/` | Nach Fachgebiet extrahierte Dashboard-Routen und UI | `_compat.py` bindet Handler derzeit noch an den globalen Namensraum von `webserver.py`; Dateien gelten daher noch nicht als eigenständige Services |
| `cogs/` | Discord-Commands, Events, Views und Integrationen | Discord-Präsentation bleibt von wiederverwendbarer Geschäftslogik getrennt |
| `pulse_shared/services/` | Wiederverwendbare fachliche Services, etwa Wiki, Ankündigungen und Schulungszuweisungen | Keine direkte Abhängigkeit von Discord, FastAPI, Cogs, Web-Routen oder globalen Laufzeitmodulen |
| `pulse_schema/` | Geordnete SQL-Definitionen f?r Core und Ultimate | SQL-Reihenfolge und bestehende Migrationen bleiben erhalten |
| `pulse_pro_styles.py`, `pulse_pro_scripts.py` | Eingebettete Dashboard-Stile und Skripte | ?ffentliche Konstanten bleiben ?ber `pulse_pro` erreichbar |
| `pulse_db.py` und weitere Stores | Bestehende Persistenz-APIs und fachliche Datenzugriffe | Öffentliche Funktionssignaturen und Datenbanken bleiben kompatibel |
| `pulse_sqlite.py` | Gemeinsamer SQLite-Verbindungslebenszyklus und Verbindungsmetriken | Bestehende Row-Formate müssen explizit erhalten werden |

Ticket-Leseabfragen und Dashboard-Aggregate liegen in `pulse_shared/services/ticket_queries.py`.
`pulse_db.py` behält die bisherigen Einstiegspunkte und stellt dafür die schreibgeschützte SQLite-Verbindung bereit.

## 2. Abhängigkeitsrichtung

Neue fachliche Logik soll nach Möglichkeit in Services liegen. Web-Routen und Discord-Cogs rufen Services auf; Services kennen die Präsentations- und Integrationsschichten nicht. Datenzugriff wird über injizierte Funktionen oder Repository-Adapter bereitgestellt.

```text
main.py / webserver.py
        |
        +-- Discord Cogs ----+
        |                    |
        +-- Web Routes ------+--> Services --> Repository / Store
                                      |
                                      +------> Infrastruktur-Adapter
```

Der aktuelle `pulse_web._compat`-Loader ist eine Übergangslösung. Er hält alte globale Laufzeitbindungen absichtlich funktionsfähig. Neue Handler sollen keine zusätzlichen impliziten Globals benötigen. Die Entkopplung erfolgt schrittweise mit expliziten Abhängigkeiten und Tests für alte Exporte und Route-Reihenfolge.

## 3. Verbindliche Regeln für neue und geänderte Module

1. **Keine stillen Vertragsänderungen.** Discord-Command-Namen, URLs, Formfelder, `custom_id`s, Statuswerte, Berechtigungen und öffentliche Python-Funktionen bleiben erhalten, sofern eine separat abgesicherte Änderung sie nicht ausdrücklich betrifft.
2. **SQLite über den gemeinsamen Wrapper.** Anwendungscode verwendet `pulse_sqlite.connect()` statt neuer direkter `sqlite3.connect()`-Aufrufe. Der Standard liefert `sqlite3.Row`; `row_factory=None` ist nur für nachweislich tuple-basierte Legacy-Verträge zu verwenden.
3. **Services bleiben integrationsfrei.** Dateien unter `pulse_shared/services/` importieren keine Discord-, FastAPI-, Webserver-, Cog- oder Dashboard-Module. Laufzeitabhängigkeiten werden injiziert.
4. **Berechtigungen fail-closed.** Serverseitige Autorisierung bleibt verbindlich. Eine Migration zu `pulse_policy` erfolgt nur nach Paritätstests mit dem bisherigen Verhalten; sie darf Rechte nicht erweitern.
5. **Migrationen sind explizite Releases.** Schema- oder Datenmigrationen benötigen eine versionierte, idempotente Migration, Sicherung, Rollback-/Restore-Tests und einen dokumentierten Rückweg. Keine produktive Migration oder Retention-Aktivierung ohne separate Freigabe.
6. **Kleine Refactorings.** Eine zusammenhängende Verantwortung pro PR. Keine mechanische Komplettverschiebung großer Dateien und keine Änderung echter Runtime-Daten.
7. **Architektur wird getestet.** Größenbudgets, Importgrenzen, Route-Snapshots, öffentliche Exporte und Regressionstests schützen die Struktur ebenso wie das Laufzeitverhalten.

## 4. Bestehende Schutzmechanismen

- `tests/test_architecture_budget.py` begrenzt die Größe von Produktions- und Web-Modulen.
- `tests/test_webserver_domain_modules.py` schützt Modulregistrierung, Legacy-Exporte und den gemeinsamen FastAPI-Kontext.
- `tests/test_route_snapshot.py` schützt aktive Routen und Handler.
- `tests/test_shared_utility_imports.py` schützt kanonische Shared-Module und Legacy-Importpfade.
- `tests/test_sqlite_closing.py` prüft Commit/Rollback, Verbindungsabschluss und Row-Factory-Verhalten.
- CI führt Ruff, Syntax-, Regression-, E2E-, Docker-, Compose- und Sicherheitsprüfungen aus.

Die Ruff-Abdeckung wird schrittweise dateiweise erweitert. Ein Modul wird erst dann in den Lint-Scope aufgenommen, wenn bestehende Findings bereinigt sind; Mass-Reformatierungen sind nicht das Ziel. Typprüfung wird zunächst auf isolierte Services und Datenverträge begrenzt, bevor sie auf die gesamte Legacy-Codebasis ausgeweitet wird.

## 5. Refactoring-Roadmap

### Phase A – Persistenz-Lifecycle vereinheitlichen
- Direkte SQLite-Verbindungen in älteren Cogs schrittweise auf `pulse_sqlite` umstellen.
- Rückgabeformen und Schema-Kompatibilität mit gezielten Tests sichern.
- Weitere Stores einzeln inventarisieren; Datenbanken nicht zusammenlegen.

### Phase B – Shared-Service-Grenzen festigen
- Importgrenzen als Tests durchsetzen.
- Geschäftslogik aus Cogs und Web-Routen in injizierbare Services verschieben.
- Kompatibilitätsfassaden für bestehende Importe erhalten.

### Phase C – Monolithische Module nach Verantwortung zerlegen
- `pulse_pro.py`, `pulse_ultimate.py`, `pulse_db.py` und `webserver.py` nur entlang fachlich geschlossener Verantwortlichkeiten aufteilen.
- Öffentliche Funktionen vorerst als dünne Delegationsfassaden beibehalten.
- Jede Extraktion erhält Aufrufer-, Berechtigungs-, Fehler- und Regressionstests.

### Phase D – Richtlinien und Datenverträge zentralisieren
- `pulse_policy` mit Paritätstests schrittweise in Routes und Cogs übernehmen.
- Bewerbungszugriffe über das vorhandene Repository bündeln.
- Datenmigrationen erst nach vollständiger Datenlandkarte, Dry-Run, Backup/Restore und separater Freigabe durchführen.

### Phase E – Qualitätsprüfungen ausweiten
- Ruff schrittweise auf alle eigenen Python-Dateien ausdehnen.
- Pyright oder Mypy zunächst für neue Services und Repository-Verträge erproben.
- Testabdeckung auf Rechte, Nebenläufigkeit, Rollbacks, Restore und externe Ausfälle konzentrieren.

## 6. Explizit außerhalb automatischer Refactorings

- Keine Produktionsdaten lesen, löschen, migrieren oder zurücksetzen.
- Keine automatische Änderung an Discord-Server, Rollen oder Nachrichten.
- Keine VPS-Deployments.
- Keine Zusammenlegung vorhandener SQLite- oder JSON-Speicher.
- Keine Löschung oder Umbenennung bestehender Funktionen, Routen, Commands oder Identifikatoren.

## Aufteilung der Verwaltungsfunktionen

Die Dashboard-Verwaltung liegt in `pulse_web/administration.py`,
`team_actions.py` und `action_dispatch.py`. Die Warnungslogik ist in
Regeln, Aktionen, Bereinigung und Rollensynchronisierung aufgeteilt.
Die Module werden weiterhin in der bisherigen Reihenfolge ?ber den
Kompatibilit?tslader eingebunden. Dadurch bleiben bestehende globale
Bindings und Tests mit Laufzeit-Patches funktionsf?hig.

Neue fachliche Logik sollte ?ber explizite Schnittstellen in Services
bereitgestellt werden. Die schrittweise Abl?sung des Kompatibilit?tsladers
bleibt eine separate Aufgabe mit Parit?tstests.
