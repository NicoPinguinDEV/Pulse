# Pulse – Architektur-Refaktor-Fortschritt

**Statusstand:** 14.12.2026 · main @ 71f55101e2c76b86e2a8d4d312d2be02fdb8bc0e  
**Produktversion:** 7.17.0

## Statusübersicht

| Paket | Status | Nachweis |
|---|---|---|
| Phase 0 – Ist-Aufnahme und Priorisierung | dokumentiert | docs/ARCHITEKTUR_REFAKTOR_AUDIT.md |
| ARCH-01 – Schulungszuweisungslogik als gemeinsamer Dienst | gemergt | PR #315; pulse_training_assignments.py |
| ARCH-02 – engere Wachstumsbudgets für Kernmodule | gemergt | PR #315; tests/test_architecture_budget.py |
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

**Teststatus:** Nicht lokal ausgeführt. Die Testfälle sind im Repository ergänzt; tatsächliches Bestehen wird erst durch den CI-Lauf bestätigt.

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

**Teststatus:** Nicht lokal ausgeführt. Der bestehende Architektur-Budget-Test wurde um eine gezielte Prüfung dieser fünf Dateien erweitert.

## Noch nicht durchgeführt

- Keine weitere fachliche Aufteilung von pulse_pro.py, pulse_ultimate.py, pulse_db.py oder Cogs seit diesem Refaktor-Paket.
- Keine vollständige dynamische Importgraph-/Zyklusanalyse.
- Keine Live-Route-Abnahme außerhalb der vorhandenen Snapshot-Tests.
- Kein lokaler vollständiger Testlauf in dieser Umgebung.
- Kein Merge nach main und kein Deployment.

## Nächste Schritte

1. Eine einzelne, klar abgegrenzte Funktionsgruppe in pulse_pro.py wählen. Vor der Extraktion aktive Routen, Aufrufer, Rechte, globale Abhängigkeiten und Regressionstests inventarisieren.
3. Die pulse_web._compat-Abhängigkeiten separat und schrittweise reduzieren; die Brücke bleibt bestehen, solange alte Handler sie benötigen.
4. Die gleiche Vorgehensweise anschließend auf pulse_ultimate.py, pulse_db.py und cogs/pulse_suite.py anwenden.

## Sicherheits- und Betriebsgrenzen

Es wurden keine Laufzeitdaten, keine Produktivdatenbanken, keine JSON-Dateien, keine Anwendungen in applications.json und keine Secrets verändert. Es gab keine Produktivkonfiguration, keine echte Discord-Aktion, keine Rollenänderung, keinen VPS-Zugriff und kein Deployment. Der Branch bleibt getrennt von main.
