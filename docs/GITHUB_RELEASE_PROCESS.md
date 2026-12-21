# GitHub-Release- und Versionsprozess

Dieses Dokument beschreibt die verbindliche Release-Automatisierung für Pulse TeamOS.

## 1. Eine Versionsquelle

Die Produktversion wird ausschließlich in `pulse_version.py` gepflegt:

```python
PULSE_VERSION = "7.17.0"
```

Keine zweite `VERSION`-Datei und keine unabhängig gepflegte Versionsnummer einführen. Vor einem Release wird die Version bewusst in einem eigenen PR erhöht. Der Release-Workflow liest genau diesen Wert und erzeugt daraus den Git-Tag `v<version>`.

## 2. Pull-Request-Standard

PR-Titel verwenden Conventional-Commit-Syntax:

| Änderung | Präfix | Beispiel |
| --- | --- | --- |
| Neue Funktion | `feat` | `feat(team): Schichtübersicht erweitern` |
| Fehlerbehebung | `fix` | `fix(tickets): Schließen eines Falls korrigieren` |
| Dokumentation | `docs` | `docs(readme): Schnellstart aktualisieren` |
| Refactoring | `refactor` | `refactor(storage): Store-Grenze extrahieren` |
| Performance | `perf` | `perf(melonly): Abfragen reduzieren` |
| Tests | `test` | `test(auth): Rechte-Regression ergänzen` |
| CI / Build | `ci` / `build` | `ci(github): Quality-Gate erweitern` |
| Wartung | `chore` | `chore(deps): Lockfile aktualisieren` |
| Sicherheit | `security` | `security(session): Cookie-Prüfung härten` |

Ein optionaler Scope in Klammern benennt den betroffenen Bereich. Ein Ausrufezeichen vor dem Doppelpunkt kennzeichnet eine Breaking Change, zum Beispiel `feat(api)!: Schnittstelle vereinheitlichen`.

Der Workflow **Pulse Pull Request Quality** prüft jeden PR-Titel, erkennt geänderte JavaScript-Dateien, ordnet Typ-/Bereichs-/Größenlabels zu und führt die Syntaxprüfung der geänderten `.mjs`-Dateien aus. Die PR-Metadatenautomation läuft mit dem vertrauenswürdigen Basisbranch und führt keinen PR-Code aus.

## 3. Labels und automatische Einordnung

Die zentrale Definition liegt in `.github/labels.json`. Die Repository-Automation legt fehlende Labels an und hält Beschreibungen/Farben auf dem definierten Stand.

- `type:*`: Art der Änderung und Kategorie in den Release Notes.
- `area:*`: fachlich betroffener Produktbereich.
- `priority:*`: Priorität; wird nach menschlicher Prüfung vergeben und nicht automatisch geraten.
- `status:needs-triage`: neue, noch nicht geprüfte Meldung.
- `size:*`: automatisch aus Additions- und Deletionsumfang eines PR berechnet.
- `skip-changelog`: Änderung bewusst aus Release Notes ausnehmen.

Bestehende Standardlabels wie `bug`, `enhancement`, `documentation`, `dependencies` und `github_actions` bleiben aus Kompatibilitätsgründen erhalten.

## 4. Issues und Meilensteine

Die zentrale Definition liegt in `.github/milestones.json`. Die Workflow-Automation synchronisiert diese Meilensteine:

- **Backlog:** Standardziel für neu eingehende Issues.
- **Next Release:** geprüfte Aufgaben, die für die nächste Version eingeplant sind.
- **Maintenance & Security:** laufende Wartungs- und Sicherheitsarbeit, die nicht an eine einzelne Produktversion gebunden ist.

Neue Issues aus den Formularen erhalten nach Möglichkeit ein Bereichslabel, ein Typ-Label und `status:needs-triage`. Solange kein Assignee und kein Meilenstein gesetzt ist, werden sie dem Repository-Eigentümer und **Backlog** zugeordnet. Bestehende Zuweisungen und Meilensteinentscheidungen werden nicht überschrieben. Prioritäten werden bewusst nicht automatisch vergeben.

## 5. Changelog und Release Notes

`.github/release.yml` enthält die Kategorien für GitHub-generated release notes. Die Einordnung basiert auf den PR-Labels. Damit sind PR-Titel, Labels und Release Notes miteinander verknüpft.

`CHANGELOG.md` bleibt das ausführliche, redaktionell gepflegte technische Änderungsprotokoll. Die GitHub-Release-Seite liefert zusätzlich pro Version einen automatisch generierten, nach Kategorien sortierten Changelog aus gemergten PRs. Release Notes werden nicht stillschweigend in die vorhandene Historie hineingeschrieben.

## 6. Release veröffentlichen

Der Workflow **Pulse Release** wird ausschließlich bewusst manuell ausgelöst:

1. Die gewünschte Release-Version in `pulse_version.py` auf `main` bereitstellen.
2. Beide Main-CI-Workflows müssen für exakt denselben aktuellen Main-Commit erfolgreich abgeschlossen sein:
   - `Pulse Quality and Security Checks`
   - `Pulse Sicherheit & Abdeckung`
3. In **Actions → Pulse Release → Run workflow** den Branch `main` auswählen.
4. `confirm_release` nur aktivieren, wenn die Version und der Veröffentlichungswunsch geprüft sind.
5. Der Workflow validiert SemVer, liest die Version aus `pulse_version.py`, verweigert bereits vorhandene Tags und prüft beide erfolgreichen Main-CI-Läufe.
6. Anschließend wird ein annotiertes Tag `v<version>` erzeugt und ein **Draft GitHub Release** mit automatisch generierten Release Notes angelegt.
7. Den Draft prüfen, Release Notes bei Bedarf redaktionell korrigieren und den Release anschließend in GitHub veröffentlichen.

Es wird kein Release bei jedem Merge automatisch veröffentlicht. Die Draft-Stufe verhindert, dass unvollständige oder umfangreiche erste Release Notes ungeprüft öffentlich erscheinen.

## 7. Merge-Schutz und erforderliche Checks

Die bestehenden Workflows für Qualität und Sicherheit laufen bereits auf Pull Requests. Zusätzlich liefert der neue Check:

`Pulse Pull Request Quality / PR-Titelkonvention, Syntax und automatische Einordnung`

Für eine echte Merge-Sperre müssen im GitHub-Ruleset **Pulse – main absichern** die zwei stabilen CI-Gates sowie dieser PR-Qualitätscheck als Required Status Checks eingetragen werden. Die Repository-Verbindung kann das Ruleset derzeit lesen, aber nicht ändern; diese administrative Einstellung muss ein Repository-Administrator speichern und mit einem Test-PR verifizieren. Bis dahin laufen die Checks zwar automatisch, sind aber nicht alle zwingend merge-blockierend.

## 8. Sicherheitsgrenzen

- Der Release-Workflow arbeitet nur auf `main` und nur nach ausdrücklicher manueller Bestätigung.
- Kein Tag wird angelegt, wenn die Version bereits veröffentlicht oder getaggt ist.
- Kein Draft wird erzeugt, wenn eines der beiden Main-CI-Gates für den aktuellen Commit fehlt oder fehlschlägt.
- Die Repository-Automation nutzt nur `GITHUB_TOKEN` mit begrenzten Issue-/PR-Rechten; keine zusätzlichen Secrets oder Drittanbieter-APIs.
- Keine Laufzeitdaten, produktiven Discord-Daten, Datenbanken oder VPS-Konfigurationen werden verändert.
