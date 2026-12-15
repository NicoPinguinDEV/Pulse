# Pulse – Architektur-Refaktor-Audit

**Geprüfte Ausgangsbasis:** 29.11.2026 · main · d3af5f61028e17411ab23daa3d124bca23907584  
**Produktversion:** 7.17.0 (pulse_version.py)  
**Arbeitsbranch:** architecture/phase-0-audit-and-budgets

## 1. Zusammenfassung

Pulse ist eine umfangreiche Python-Anwendung, in der Discord-Bot und FastAPI-Dashboard bewusst im selben Prozess laufen. Es gibt bereits eine sinnvolle erste Trennung: Discord-Integrationen liegen in cogs/, Web-Routen in pulse_web/, und zahlreiche gemeinsame Funktionen liegen in pulse_*.py-Modulen.

Die Trennung ist jedoch noch nicht durchgängig. Insbesondere werden die extrahierten Web-Domänen über pulse_web._compat weiterhin im globalen Namespace von webserver.py ausgeführt. Mehrere große Module bündeln jeweils viele Funktionen und technische Verantwortlichkeiten. Zusätzlich gab es mindestens eine konkrete Abhängigkeitsumkehr: pulse_features.py importierte eine Persistenzfunktion direkt aus cogs.pulse_suite.py.

Dieser Audit unterscheidet zwischen bestätigten Befunden, Architektur-Risiken und Punkten, die erst durch lokale Laufzeit- oder Importgraph-Analysen bestätigt werden können. Er behauptet keine vollständige dynamische Abhängigkeitsanalyse.

## 2. Gemessene Modulgrößen

Die Zeilenzahlen wurden aus den Dateien der geprüften GitHub-Baseline ermittelt und entsprechen der Zählweise der bestehenden Architektur-Budget-Tests (nichtleere oder leere Quelltextzeilen werden gleichermaßen gezählt).

| Modul | Zeilen | Definitionen* | Befund |
|---|---:|---:|---|
| pulse_pro.py | 4.019 | 118 | Größtes gemessenes Kernmodul; nur 481 Zeilen unter dem globalen 4.500-Limit |
| pulse_ultimate.py | 3.716 | 140 | Vereint mehrere Funktions- und Laufzeitbereiche |
| webserver.py | 3.351 | 119 | Stabiler Kompositionspunkt, enthält aber weiterhin zentrale Laufzeitdienste |
| pulse_db.py | 2.998 | 120 | Umfangreicher gemeinsamer Datenzugriffsbereich |
| cogs/pulse_suite.py | 3.009 | 192 | Umfangreiche Mischung aus Cog-Integration, Persistenz, Fachfunktionen und Routen |
| pulse_web/administration.py | 2.113 | 28 | Größtes gemessenes Web-Domain-Modul |
| pulse_web/tickets.py | 2.044 | 55 | Großer fachlicher Bereich mit mehreren Verantwortlichkeiten |
| pulse_web/backups.py | 1.587 | 38 | Backup- und Restore-Oberfläche |
| pulse_web/dashboard.py | 1.546 | 32 | Dashboard, Einstieg und Aktivitätsansichten |
| pulse_web/applications.py | 1.265 | 31 | Bewerbungs- und Interviewabläufe |
| pulse_web/team.py | 1.195 | 20 | Teamseiten und zugehörige Abläufe |
| cogs/tickets.py | 2.040 | 92 | Discord-Integration mit umfangreicher Ticket-Logik |
| cogs/voice_support.py | 1.722 | 68 | Voice-Integration und Supportabläufe |

*Die Definitionszahl ist eine einfache Inventur der def/class-Zeilen einschließlich verschachtelter Definitionen. Sie ist kein Maß für Komplexität oder Testabdeckung.

Das bestehende tests/test_architecture_budget.py setzt bereits ein globales Limit von 4.500 Zeilen pro Produktionsmodul sowie 2.500 Zeilen für pulse_web-Domänen. Die neuen, engeren Budgets für die fünf größten Kernmodule sind als temporäre Anti-Wachstumsgrenzen gedacht, nicht als Zielgrößen.

## 3. Tatsächlicher Architekturfluss

### 3.1 Prozess und Discord-Bot

main.py ist mit 265 Zeilen ein vergleichsweise kleiner Einstiegspunkt. prepare_process() lädt die Umgebung und validiert das Datenverzeichnis vor den Laufzeitimporten. CustomBot.setup_hook() übergibt die Bot-Instanz an die FastAPI-App, lädt die Python-Dateien aus cogs/, ergänzt Command-Gruppen, setzt die Sichtbarkeit, synchronisiert den Command-Baum und startet Automation sowie Uvicorn.

Die Cog-Ladung basiert derzeit auf dem Inhalt des cogs-Verzeichnisses und nicht auf einem expliziten, typisierten Extension-Manifest. Das ist zunächst kein nachgewiesener Fehler; Abhängigkeiten und Reihenfolge müssen vor einer Änderung inventarisiert werden.

### 3.2 Web-Dashboard

webserver.py bleibt der stabile Import- und Kompositionspunkt. Die Fachbereiche wurden in pulse_web/ verteilt. Die Dateien sind damit organisatorisch getrennt, aber nicht vollständig unabhängig:

- pulse_web._compat lädt die Moduldateien und führt ihren Code mit exec(code, namespace, namespace) in der gemeinsamen webserver-Namespace aus.
- Die Handler behalten dadurch Zugriff auf zur Laufzeit rebundene Globals, gepatchte Testabhängigkeiten und bestehende Kompatibilität.
- Die Route-Registrierungsreihenfolge ist relevant, weil überlappende Pfade und remove_and_add die tatsächlich aktive Implementierung beeinflussen können.

Die Kompatibilitätsbrücke darf deshalb nicht entfernt oder durch einfache Einzelimporte ersetzt werden. Der sichere Weg ist, benötigte Abhängigkeiten je Modul explizit zu machen und die Brücke nur nach passenden Regressionstests schrittweise zu reduzieren.

### 3.3 Fachlogik zwischen Web und Bot

Ein bestätigtes Beispiel für eine unerwünschte Schichtabhängigkeit war die Schulungszuweisung: pulse_features.py importierte mark_training_assignment_result aus cogs.pulse_suite.py. Ein Web-Feature hing damit von einer Discord-Cog-Datei ab, obwohl die Funktion nur den bestehenden Schulungszuweisungs-Datensatz aktualisierte.

**In diesem Arbeitsbranch behoben:** Die Persistenzlogik liegt kanonisch in `pulse_shared/services/training_assignments.py`; der alte Root-Import `pulse_training_assignments` bleibt ein Alias auf dasselbe Modulobjekt. Dashboard und Discord-Cog verwenden den gemeinsamen Dienst. Die bisherige Cog-Funktion bleibt als Kompatibilitätsfassade erhalten und übergibt ihren bisherigen `DB_PATH` an den Dienst. Die bestehende Datenbankdatei, Tabelle, Spalten und Statuswerte bleiben unverändert.

Zusätzlich liegen geplante Ankündigungen und Wiki-Versionierung kanonisch in `pulse_shared/services/scheduled_announcements.py` bzw. `pulse_shared/services/wiki.py`. Die früheren Root-Importpfade für Ankündigungen sowie die bisherigen `pulse_db`-Wiki-Funktionen bleiben kompatibel.

### 3.4 Weitere beobachtete Integrations-Abhängigkeiten

Eine repository-weite Quelltextsuche zeigt weitere direkte Abhängigkeiten zwischen allgemeinen Fach-/Web-Modulen und Cog-Dateien. Diese Einträge sind **Prüfkandidaten**, nicht automatisch Fehler: Bei Discord-spezifischen Operationen kann ein Cog die richtige Integrationsgrenze sein. Vor einer Extraktion muss geprüft werden, ob nur ein Datenspeicher/Helper genutzt wird oder tatsächlich Discord-Laufzeitverhalten benötigt wird.

| Aufrufer | Cog-Abhängigkeit (beobachtet) | Nächste Prüfung |
|---|---|---|
| pulse_pro.py | cogs.voice_support (DEFAULT_HOURS, DAYS, DAY_NAMES) | Konstanten in ein neutrales Konfigurations-/Domain-Modul verschieben, falls sie auch außerhalb des Cogs fachlich gebraucht werden |
| pulse_cockpit.py / pulse_consistency.py | cogs.voice_support.get_cases | Prüfen, ob ein read-only Ticket-/Voice-Repository die Daten bereitstellen kann |
| pulse_ticket_access.py | cogs.tickets (category_meta, ticket_category_definitions, category_roles) | Ticket-Kategoriedaten und reine Zugriffspolitik von Discord-Channel-Auflösung trennen |
| pulse_case_registry.py | cogs.ai_moderation (CASES_PATH) | Speicherpfad/Repository der KI-Fälle unabhängig vom Cog verfügbar machen |
| pulse_admin.py / pulse_public_site.py | cogs.welcome bzw. cogs.teamliste | Prüfen, welche Teile reine Darstellung/Domain-Logik sind und welche Discord-Memberdaten benötigen |
| cogs/pulse_suite.py | cogs.tickets.ticket_category_definitions | Gemeinsame Ticket-Kategorien als neutrales Modul oder Service prüfen; keine doppelte Definition schaffen |
| pulse_panels.py | mehrere Discord-Cogs (u. a. dienst, tickets) | Als explizite Discord-Integrationskoordination bewerten; nicht blind in einen generischen Domain-Service verlagern |

Die Treffer stammen aus einer statischen Suche im Repository. Dynamische Importpfade oder seltene Codepfade können damit fehlen. Ein vollständiger Importgraph mit Zykluserkennung ist weiterhin offen.

### 3.5 Datenhaltung

pulse_db.py und weitere SQLite-Stores bilden eine historisch gewachsene Persistenzschicht. Die Größenmessung allein beweist weder doppelte Daten noch fehlerhafte Transaktionen. Vor einer Aufteilung müssen Tabellenverantwortung, Aufrufer, Connection-Lifecycle, Locks, Transaktionen und Test-Fixtures pro Store erfasst werden.

Es wurde keine Schemaänderung vorgenommen. Es wurde keine JSON-Datei migriert, kein produktiver Datenbestand gelesen oder verändert und kein Wechsel des Speichersystems eingeleitet.

## 4. Vorhandene Schutzmechanismen

Bereits vorhanden und weiterzuverwenden sind unter anderem:

- tests/test_architecture_budget.py: Größenlimits für Produktions- und Webmodule.
- tests/test_webserver_domain_modules.py: Reihenfolge der Web-Domänen, Kompatibilitätsexporte, gemeinsame Globals und Größenprüfungen.
- tests/test_route_snapshot.py sowie docs/ROUTEN.md und docs/routen_snapshot.json: aktive Routen und Registrierungsverhalten.
- Die CI-Workflowdefinition führt Ruff, compileall, Feature-Smoke- und Smoke-Tests sowie unittest discovery aus.
- Der Qualitätsworkflow enthält außerdem Secret-Scanning und ein Dependency-Audit gegen requirements.lock.

Diese vorhandenen Prüfungen sollen erweitert und nicht durch einen neuen parallelen Prüfmechanismus ersetzt werden.

## 5. Priorisierte Risiken und nächste Architekturpakete

| Priorität | Bereich | Bestätigter Befund | Sichere nächste Maßnahme |
|---|---|---|---|
| P1 | pulse_web._compat | Web-Domänen teilen weiterhin webserver.__dict__ | Abhängigkeiten der Domain-Module einzeln inventarisieren; explizite Schnittstellen und Tests zuerst |
| P1 | pulse_pro.py | 4.019 Zeilen und viele Funktionsbereiche | Fachliche Funktionsgruppen und aktive Route-Handler inventarisieren; einen klar abgegrenzten Bereich pro PR extrahieren |
| P1 | pulse_ultimate.py | 3.716 Zeilen mit Web-, Daten- und Laufzeitfunktionen | Runtime-/Automation-, Kalender-/Umfrage- und Web-Verantwortlichkeiten getrennt prüfen |
| P1 | pulse_db.py | 2.998 Zeilen und zahlreiche Definitionen | Datenzugriffsbereiche nach bestehender Tabellenverantwortung strukturieren, ohne Schemaänderungen |
| P1 | cogs/pulse_suite.py | 3.009 Zeilen und 192 Definitionen | Gemeinsame Fachlogik in unabhängige Services verlagern; Cog-Schnittstellen als Fassade behalten |
| P2 | webserver.py | 3.351 Zeilen und zentrale Laufzeitverantwortung | Kompositionspunkt erhalten; nur eindeutig abgrenzbare Dienste extrahieren |
| P2 | cogs/tickets.py / voice_support.py | Große Integrationsmodule | Discord-Views, Interaktionen und Geschäftslogik schrittweise anhand realer Aufrufer trennen |
| P2 | Testarchitektur | Umfangreiche bestehende Tests, aber nicht jede Prüfung beweist Laufzeitverhalten | Neue Extraktionen mit Verhaltenstests absichern; reine Quelltextprüfungen nicht blind löschen |

Ein vollständiger zirkulärer Importgraph wurde mit diesem GitHub-only-Audit nicht dynamisch erzeugt. Die genannten Abhängigkeiten sind konkrete Quelltextbefunde oder Risiken, keine Behauptung, dass alle möglichen Importzyklen abschließend erkannt wurden.

## 6. Verbindliche Refaktorregeln

1. Bestehende URLs, HTTP-Methoden, Formfelder, Responses, Slash-Commands, Optionen, custom_id-Werte, Rollen- und Kanal-IDs, JSON-Schlüssel sowie Tabellen und Spalten bleiben unverändert.
2. Keine Änderung an applications.json, keine Produktivdatenmigration und kein automatischer Wechsel zu SQLite.
3. Neue Services enthalten fachliche Logik und Datenzugriffe; Cogs und Web-Routen bleiben Integrationsschichten.
4. Bestehende öffentliche Importe bleiben als Kompatibilitätsfassaden erhalten, bis ihre Aufrufer migriert und getestet sind.
5. Die aktive Route und deren Reihenfolge müssen vor jedem Web-Refaktor anhand des Route-Snapshots bestätigt werden.
6. Jede Extraktion erhält gezielte Tests für Erfolgs-, Fehler- und Berechtigungsfälle sowie einen Review des vollständigen Diffs.
7. Keine Tests mit echten Discord-Aktionen, produktiven Datenbanken oder echten Bewerbungs-/Teamakten.
8. Das Container-RAM-Budget und bestehende Scheduler-/Rate-Limit-Regeln bleiben verbindlich.

## 7. Grenzen dieses Audits

Die Prüfung basiert auf dem GitHub-Dateibaum, den gelesenen Quelltexten, vorhandenen Architektur-/Testdokumenten und den Workflowdefinitionen der Baseline. In dieser Arbeitsumgebung wurde kein vollständiger lokaler Checkout ausgeführt. Daher wurden durch diesen Audit keine lokalen Ruff-, compileall- oder Python-Testläufe behauptet. Importzyklen, dynamisch registrierte Routen und reale Laufzeitabhängigkeiten müssen in der weiteren Umsetzung mit den vorhandenen Tests und einer lokalen Ausführung abgesichert werden.

Es wurden keine VPS- oder Docker-Änderungen, keine Live-Discord-Aktionen, keine Produktivkonfigurationen und keine Laufzeitdaten geändert.
