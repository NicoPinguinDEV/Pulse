# Pulse – Architektur-Refaktor-Fortschritt

**Statusstand:** 14.12.2026 · main @ ce021d488274c06b90a15196935515a08bee7c2f  
**Produktversion:** 7.17.0

## Statusübersicht

| Paket | Status | Nachweis |
|---|---|---|
| Phase 0 – Ist-Aufnahme und Priorisierung | dokumentiert | docs/ARCHITEKTUR_REFAKTOR_AUDIT.md |
| ARCH-01 – Schulungszuweisungslogik als gemeinsamer Dienst | gemergt | PR #315; pulse_training_assignments.py |
| ARCH-02 – engere Wachstumsbudgets für Kernmodule | gemergt | PR #315; tests/test_architecture_budget.py |
| ARCH-04 – gemeinsame Persistenzdienste bündeln | in PR #327 | `pulse_shared/services/`; Import- und Verhaltenstests |
| ARCH-05 – reine Fachhilfen in `pulse_shared/utils/` bündeln | in PR #327 | vier Modul-Aliase; vorhandene Fachtests bleiben aktiv |
| ARCH-06 – Wiki-Persistenz aus `pulse_db.py` extrahieren | in PR #327 | `WikiStore`; bestehende pulse_db-Fassade und Versionsregressionen |
| CI-/Regressionsergebnis | erfolgreich | Main-Merge-Commit 2db69c6007ff1ba73686cbc52adc12869ecdca14; beide zentralen CI-Workflows grün |
| Weitere Modularisierung | offen | priorisierte Schritte im Architektur-Audit |

## ARCH-01 – Gemeinsamer Schulungszuweisungsdienst

**Ausgangslage:** pulse_features.py importierte eine reine Persistenzfunktion aus cogs.pulse_suite.py. Damit hing der Web-Fachbereich von einer Discord-Integrationsdatei ab.

**Änderung:**
- Neue Datei pulse_training_assignments.py enthält die Update-Logik für die vorhandene Tabelle suite_training_assignments.
- pulse_features.py importiert den Dienst direkt.
- cogs/pulse_suite.py exportiert weiterhin mark_training_assignment_result() und delegiert an den neuen Dienst. Der bestehende DB_PATH wird explizit übergeben, sodass die bisherige Test-Isolierung erhalten bleibt.
- tests/test_training_assignments.py enthält zusätzlich einen direkten Verhaltenstest des neuen Dienstes.

**Kompatibilität und Daten:** Die bestehende Tabelle, SQL-Spalten, Statuswerte und die Datei pulse_suite.db bleiben unverändert. Fehlversuche sind weiterhin No-op; nur Zeilen mit Status assigned werden bei bestandenem Versuch auf passed gesetzt. Bereits bestandene Zuweisungen werden nicht verändert.

**Teststatus:** In der damaligen Arbeitsumgebung nicht lokal ausgeführt. Nach dem Merge von PR #315 liefen `Pulse Quality and Security Checks` (Run 46281581868) und `Pulse Sicherheit & Abdeckung` (Run 46281581932) für den Merge-Commit erfolgreich.

## ARCH-02 – Anti-Wachstumsbudgets

Die bestehende globale Grenze bleibt unverändert (4.500 Zeilen pro Produktionsmodul; 2.500 Zeilen pro Web-Domain). Zusätzlich gelten temporäre, ungefähr fünf Prozent über dem Stand von main@d3af5f6 liegende Grenzen:

| Datei | Baseline | Neues Limit |
|---|---:|---:|
| pulse_pro.py | 4.019 | 4.220 |
| pulse_ultimate.py | 3.716 | 3.902 |
| pulse_db.py | 2.998 | 3.148 |
| webserver.py | 3.351 | 3.519 |
| cogs/pulse_suite.py | 3.009 | 3.160 |

Diese Werte sind Obergrenzen gegen weiteres Anwachsen, keine gewünschte Modulgröße. Bei einer bewussten Extraktion muss die Inventur im selben Refaktorpaket aktualisiert werden.

**Teststatus:** In der damaligen Arbeitsumgebung nicht lokal ausgeführt. Der Architektur-Budget-Test wurde um die fünf gezielten Grenzen erweitert; die Quality-/Security-CI des Merge-Commits (Run 46281581868) war erfolgreich.

## Noch nicht durchgeführt

- Keine weitere fachliche Aufteilung von pulse_pro.py, pulse_ultimate.py, pulse_db.py oder Cogs seit diesem Refaktor-Paket.
- Keine vollständige dynamische Importgraph-/Zyklusanalyse.
- Keine Live-Route-Abnahme außerhalb der vorhandenen Snapshot-Tests.
- Kein lokaler vollständiger Testlauf in dieser Umgebung.
- Das vorliegende Fortschrittsdokument selbst nimmt keine Live-Änderungen oder Deployments vor.

## Nächste Schritte

1. Eine einzelne, klar abgegrenzte Funktionsgruppe in pulse_pro.py wählen. Vor der Extraktion aktive Routen, Aufrufer, Rechte, globale Abhängigkeiten und Regressionstests inventarisieren.
2. Die pulse_web._compat-Abhängigkeiten separat und schrittweise reduzieren; die Brücke bleibt bestehen, solange alte Handler sie benötigen.
3. Die gleiche Vorgehensweise anschließend auf pulse_ultimate.py, pulse_db.py und cogs/pulse_suite.py anwenden.

## Sicherheits- und Betriebsgrenzen

Es wurden keine Laufzeitdaten, keine Produktivdatenbanken, keine JSON-Dateien, keine Anwendungen in applications.json und keine Secrets verändert. Das Architekturpaket änderte keine Produktivkonfiguration, führte keine echte Discord-Aktion oder Rollenänderung aus und griff nicht auf den VPS zu. PR #315 wurde separat gemergt; die Produktionsbereitstellung bleibt ein eigener kontrollierter Vorgang.


## ARCH-03 – Geplante Ankündigungen aus pulse_db.py extrahieren

**Arbeitsbranch:** `refactor/scheduled-announcement-storage`  
**Status:** Implementiert; beide zentralen PR-CI-Workflows erfolgreich; Diff manuell geprüft.

- Die Lifecycle-Logik für geplante Ankündigungen liegt kanonisch in `pulse_shared/services/scheduled_announcements.py`; `pulse_scheduled_announcements.py` bleibt als Kompatibilitätsalias bestehen: Entwurf, Zwei-Personen-Freigabe, Fälligkeitsübernahme, Abbruch, Fehlerstatus und atomarer Abschluss mit Historieneintrag.
- `ScheduledAnnouncementStore` erhält Datenbank-Kontextmanager, ID-Generator und UTC-Uhr als Abhängigkeiten. Das Fachmodul importiert weder `pulse_db`, FastAPI noch Discord.
- `pulse_db.py` behält alle bisherigen öffentlichen Funktionsnamen und Signaturen als dünne Kompatibilitätsfassade. Die globale DB-Verbindung und das Schema bleiben in `pulse_db.py`.
- Die bestehende Datenbanktabelle, Spalten, Statuswerte und SQL-Übergänge werden nicht geändert.
- `pulse_db.py` sinkt von 2.999 auf 2.859 Zeilen (140 Zeilen weniger). Das temporäre Größenbudget wird von 3.148 auf 3.000 gesenkt; für das neue Fachmodul gilt eine Grenze von 300 Zeilen.
- Der bestehende End-to-End-Speichertest wird um die UTC-Normalisierung von Zeitstempeln mit Offset ergänzt.

**Prüfnachweis:** `Pulse Quality and Security Checks` (Run 49282543300) und `Pulse Sicherheit & Abdeckung` (Run 49282543236) erfolgreich. Kein VPS-Deployment; Produktionsdaten und Live-Discord bleiben unberührt.


## ARCH-04 – Gemeinsame Persistenzdienste bündeln

**Arbeitsbranch:** `refactor/shared-services-package-structure`  
**Pull Request:** #327  
**Status:** Implementiert; CI-Auswertung des aktualisierten PR-Stands ausstehend.

- `ScheduledAnnouncementStore` liegt kanonisch in `pulse_shared/services/scheduled_announcements.py`; `pulse_db.py` verwendet den neuen Importpfad direkt.
- Die Schulungszuweisungslogik liegt kanonisch in `pulse_shared/services/training_assignments.py`; `cogs/pulse_suite.py` verwendet den neuen Importpfad direkt.
- Die bisherigen Root-Pfade `pulse_scheduled_announcements` und `pulse_training_assignments` bleiben als Aliase auf exakt dieselben Modulobjekte bestehen.
- Die Import-Kompatibilitätstests prüfen die Identität beider alten und neuen Pfade. Bestehende Verhaltenstests für Ankündigungsfreigaben und Schulungszuweisungen bleiben unverändert aktiv.
- Es wurden keine Datenbankschemas, SQL-Übergänge, Dateipfade, Statuswerte oder öffentlichen Funktionssignaturen geändert.

**Betriebsgrenzen:** Keine Laufzeitdaten, keine Produktivdatenbank, keine Discord-Konfiguration und keine VPS-Bereitstellung wurden angefasst.


## ARCH-05 – Reine Fachhilfen in `pulse_shared/utils/` bündeln

**Arbeitsbranch:** `refactor/shared-services-package-structure`  
**Pull Request:** #327  
**Status:** Implementiert; erneute CI-Prüfung auf dem aktualisierten PR-Commit.

- Bewerbungs-Dublettenprüfung: `pulse_shared/utils/application_duplicates.py`.
- Schichterinnerungen: `pulse_shared/utils/shift_reminders.py`.
- Schichtregeln und Abdeckungsprüfung: `pulse_shared/utils/schedule_rules.py`.
- Personal- und Ticketlastprognosen: `pulse_shared/utils/staffing_forecast.py`.
- Alle vier Implementierungen wurden unverändert verschoben. Die bisherigen Root-Importnamen bleiben als Modul-Aliase bestehen; die internen Aufrufer verwenden die kanonischen Paketpfade.
- Die vorhandenen Fachtests bleiben erhalten. Die Import-Kompatibilitätstests prüfen zusätzlich die Objektidentität der alten und neuen Importpfade.

Keine Berechtigungen, Routes, Command-Namen, Dateiformate, Datenbankstrukturen oder Funktionslogik geändert.


## ARCH-06 – Wiki-Persistenz aus `pulse_db.py` extrahieren

**Arbeitsbranch:** `refactor/shared-services-package-structure`  
**Pull Request:** #327  
**Status:** Implementiert; CI-Prüfung auf dem aktualisierten PR-Commit erforderlich.

- Die Wiki-Persistenz liegt kanonisch in `pulse_shared/services/wiki.py` als injizierbarer `WikiStore`.
- `pulse_db.py` behält die bisherigen Funktionen und Signaturen für Anlegen, Bearbeiten, Auflisten, Lesen, Versionshistorie, Wiederherstellen und Löschen. Die privaten Snapshot-Helfer bleiben ebenfalls als Fassade verfügbar.
- `connect`, `make_id` und `_now` werden bei jedem Aufruf aus dem aktuellen `pulse_db`-Modul injiziert. Damit bleiben bestehende Tests und Laufzeit-Patches auf `DB_PATH` und die Abhängigkeiten wirksam.
- SQL-Statements, Tabellen, Spalten, Statuswerte und die immutable Versionshistorie bleiben unverändert. Es gibt keine Migration und keinen Zugriff auf Produktionsdaten.
- `pulse_db.py` sinkt in diesem Schritt von 2.859 auf 2.754 Zeilen; der neue Service hat ein eigenes Wachstumsbudget von 320 Zeilen.
- Die vorhandenen Tests in `tests/test_wiki_versioning.py`, `tests/test_wiki_plus.py` und den Dashboard-/Smoke-Tests bleiben die Verhaltensregressionen.

**Betriebsgrenzen:** Keine Live-Datenbank, keine Discord-Konfiguration und kein VPS-Deployment wurden angefasst.
