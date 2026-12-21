# GitHub Quality Gates – Pulse

Stand: 21.12.2026  
Repository: `NicoPinguinDEV/Pulse`  
Zielbranch: `main`

## 1. Zweck

Diese Dokumentation beschreibt die tatsächliche CI/CD-Prüfkette und den verifizierten Stand des GitHub-Rulesets. Ein erfolgreicher Workflow-Lauf ist nicht gleichbedeutend mit einer Merge-Sperre: Das Ruleset muss die stabilen Gate-Checks ausdrücklich als Required Status Checks verlangen.

## 2. Verifizierter Ruleset-Stand

Ruleset **Pulse – main absichern**, ID `27350563`:

| Einstellung | Aktuell verifiziert |
|---|---|
| Enforcement | Active |
| Ziel | `refs/heads/main` |
| Pull Requests erforderlich | Ja |
| Branch-Löschung verboten | Ja |
| Non-Fast-Forward / Force-Push verboten | Ja |
| Bypass-Akteure | Keine |
| Administrator-Bypass | `current_user_can_bypass: never` |
| Required Status Checks | **Leer (`[]`)** |
| Strict Status Checks | Aus |
| Erforderliche Approvals | 0 |
| Review-Thread-Auflösung | Aus |

Die klassische Branch-Protection-Abfrage lieferte HTTP 403 für die verbundene GitHub-Integration. Die klassische Branch-Protection-Konfiguration ist daher nicht separat bestätigt.

### 2.1 Manuell im Ruleset einzurichten

Unter **Repository → Settings → Rules → Rulesets → Pulse – main absichern**:

1. Required Status Checks aktivieren und exakt diese drei Check-Namen auswählen:
   - `Required CI gate (merge + deploy)`
   - `Required security gate (merge + deploy)`
   - `PR-Titelkonvention, Syntax und automatische Einordnung` aus **Pulse Pull Request Quality**.
2. „Require branches to be up to date“ aktivieren.
3. Review-Thread-Auflösung aktivieren.
4. Approval-Anforderung bei 0 belassen, solange kein unabhängiger Reviewer verfügbar ist. Erst nach Einrichtung eines zweiten berechtigten Reviewers auf 1 erhöhen.
5. Die vorhandenen PR-, Lösch- und Non-Fast-Forward-Regeln beibehalten; Bypass-Liste leer lassen.

Die GitHub-Verbindung dieser Prüfung kann Rulesets lesen, aber nicht ändern. Die obigen administrativen Änderungen müssen daher durch einen Repository-Administrator erfolgen. Issue #121 bleibt bis zur Verifikation per Test-PR offen.

## 3. Verbindliche CI-Gates

### 3.1 `Pulse Quality and Security Checks`

Workflow: `.github/workflows/python-syntax.yml`

Der Job `Required CI gate (merge + deploy)` hat `if: always()` und wartet auf:

- Secret-Scan (Gitleaks).
- Dependency-Audit gegen `requirements.lock`.
- Ruff-Lint, Python-Syntax und Feature-/Regressionstests.
- Regressionstests mit der Python-Version des Produktionsimages.
- E2E-Pfadfilter.
- Docker-Image-Build und Read-only-Container-Test.
- Docker-Compose-Integration.

Der Gate schlägt fehl, sobald ein Pflichtjob fehlt oder nicht `success` zurückgibt. Der E2E-Test darf nur dann `skipped` sein, wenn der erfolgreiche Pfadfilter `e2e=false` ausgegeben hat. Der optionale Schichthistorie-Benchmark läuft nur bei manuellem Start oder auf dem vorgesehenen Feature-Branch; nur dort ist ein Skip außerhalb des Pflichtumfangs.

### 3.2 `Pulse Sicherheit & Abdeckung`

Workflow: `.github/workflows/security.yml`

Der Job `Required security gate (merge + deploy)` akzeptiert ausschließlich einen erfolgreichen `Lock-Datei (Hashes) + pip-audit`-Job. Dieser prüft die hash-geprüfte Runtime-Lockdatei, bekannte Dependency-Schwachstellen und die Tests mit Coverage.

### 3.3 `Pulse Pull Request Quality`

Workflow: `.github/workflows/pull-request-quality.yml`

Der Job-Check heißt **`PR-Titelkonvention, Syntax und automatische Einordnung`**. Er verlangt Conventional-Commit-Titel, ergänzt Typ-/Bereichs-/Größenlabels anhand von Titel und Dateien und prüft geänderte `.mjs`-Dateien mit `node --check`, ohne sie auszuführen.

Der Workflow verwendet das weniger privilegierte `pull_request`-Ereignis. Er checkt ausschließlich den vertrauenswürdigen Basisbranch aus, lädt geänderte `.mjs`-Dateien anhand der unveränderlichen PR-Head-SHA nur als Rohdaten von GitHub und führt darauf ausschließlich `node --check` aus. Kein PR-Code wird ausgeführt. Label-Synchronisierung und Labeländerungen werden nur mit schreibberechtigtem Token versucht; bei Fork-/Dependabot-PRs werden sie nachvollziehbar übersprungen, während Titel- und Syntaxprüfung weiterlaufen.

### 3.4 Automatische Issue-Einordnung

Workflow: `.github/workflows/repository-automation.yml`

- synchronisiert Labels aus `.github/labels.json` und Meilensteine aus `.github/milestones.json`;
- ordnet neue Issues anhand ihrer Formularauswahl einem Produktbereich zu und ergänzt Typ-/`status:needs-triage`-Labels;
- setzt den Repository-Eigentümer nur dann als Assignee, wenn noch niemand zugewiesen ist;
- ordnet neue Issues dem Meilenstein **Backlog** nur dann zu, wenn noch kein Meilenstein gesetzt ist.

Bestehende Assignees, Meilensteinentscheidungen und manuell vergebene Prioritäten werden nicht automatisch überschrieben.

### 3.5 Release- und Versionsverwaltung

Workflow: `.github/workflows/publish-release.yml`

Der manuell bestätigte Workflow liest die einzige Versionsquelle `pulse_version.py`, prüft SemVer und doppelte Tags, verlangt erfolgreiche Main-CI für exakt denselben Commit und erstellt ein annotiertes Tag sowie einen Draft-Release mit automatisch generierten Release Notes. Der Release wird nicht automatisch veröffentlicht.

## 4. Gitleaks

Gitleaks läuft im Job `Repository auf offengelegte Geheimnisse prüfen` mit der per Commit-SHA gepinnten Action.

- **Push:** Der Action-Log zeigt `--first-parent <before>^..<sha>`; damit wird der neue First-Parent-Bereich gescannt, nicht die gesamte Historie.
- **Pull Request:** Der Log zeigt den PR-Commit-Bereich; bei PR #354 wurden 17 Commits gescannt.
- **Schedule:** `actions/checkout` verwendet `fetch-depth: 0`; der Wochenlauf scannt die vollständige erreichbare Historie. Run 50808432509 zählte 3.309 Commits.

Der fehlgeschlagene Wochenlauf vom 21.12.2026 wurde durch einen historischen Fehlalarm in der Ignore-Datei verursacht: `9e972bfd7b27f4a19c6b9b0cd0771d5033399286:.gitleaksignore:generic-api-key:10`. Es handelt sich um den erklärenden Test-Kommentar zu einer Anfrageart, nicht um ein Secret. Die Ausnahme ist ausschließlich dieser Fingerprint; keine Regel, Datei oder Verzeichnis wird pauschal ignoriert. Der separate Fingerprint für `tests/test_privacy_requests.py` war bereits korrekt behandelt.

**Nachweis der Läufe:**
- Vollhistorischer Wochenlauf mit Fehlalarm: [50808432509](https://github.com/NicoPinguinDEV/Pulse/actions/runs/50808432509).
- Aktueller main-Push mit erfolgreichem Gitleaks-Job: [50898887042](https://github.com/NicoPinguinDEV/Pulse/actions/runs/50898887042).
- PR-Scan #354 mit 17 Commit-Prüfungen: [50898056031](https://github.com/NicoPinguinDEV/Pulse/actions/runs/50898056031).

Der vollständige Historien-Scan ist wöchentlich aktiv. Die Korrektur des historischen Fingerprints muss nach Merge durch den nächsten Schedule bestätigt werden; Push- und PR-Diff-Scans allein sind dafür kein Ersatz.

## 5. Deployment-Gate

`.github/workflows/deploy-vps.yml` startet automatisch nur bei erfolgreich abgeschlossenen Push-Workflows auf `main` und nur, wenn `PULSE_AUTO_DEPLOY=true` gesetzt ist. Vor dem Deployment werden:

- beide Workflow-Läufe auf dieselbe vollständige Commit-SHA geprüft,
- die erwarteten Pflichtjobs verlangt,
- fehlende oder unvollständige Joblisten abgewiesen,
- nur ausdrücklich zugelassene bedingte Skips akzeptiert,
- ein inzwischen überholter `main`-Commit abgewiesen.

Der VPS-Prüfer `scripts/verify_github_ci.py` wiederholt diese Prüfung unabhängig und blockiert fehlende, alte oder nicht erfolgreiche CI-Ergebnisse. Der Deployment-Job hat ein 30-Minuten-Limit.

## 6. Workflow-Berechtigungen und Supply Chain

- Standardberechtigung der CI-Workflows: `contents: read`.
- Der Gitleaks-Job erhält nur `contents: read`. PR-Kommentare sind mit `GITLEAKS_ENABLE_COMMENTS=false` deaktiviert, damit Fork-PRs keine Schreibrechte benötigen. Der Scanner-Fehler selbst bleibt ein fehlgeschlagener Pflichtjob.
- Deploy und Bootstrap erhalten `actions: read` und `contents: read`; VPS-Zugriff erfolgt über die vorgesehenen Environment-Secrets und SSH.
- Externe Actions in den geprüften Workflows sind auf vollständige 40-stellige Commit-SHAs gepinnt; es wurde kein beweglicher Action-Tag gefunden.
- Die Anwendungs-, Security- und PR-Metadaten-CI nutzen `pull_request`. Der PR-Metadatenworkflow checkt ausschließlich den vertrauenswürdigen Basisbranch aus; geänderte Dateien werden als Daten gelesen und nur syntaktisch geprüft, niemals ausgeführt.
- Job-Limits begrenzen Laufzeiten. Der Lock-Audit und der VPS-Deploy haben 30 Minuten Laufzeitlimit.

## 7. Letzter erfolgreicher Qualitätsnachweis

Main-Commit: `b20c892b67759554fdfbf1f37bc51ce8c294115d` (21.12.2026).

- [Pulse Quality and Security Checks – 50898887042](https://github.com/NicoPinguinDEV/Pulse/actions/runs/50898887042): erfolgreich, einschließlich Gitleaks, Regressionstests, E2E, Docker und Required-CI-Gate.
- [Pulse Sicherheit & Abdeckung – 50898887470](https://github.com/NicoPinguinDEV/Pulse/actions/runs/50898887470): erfolgreich, einschließlich pip-audit und Required-Security-Gate.

Diese Erfolge sind ein Nachweis der CI-Ausführung. Solange die beiden Check-Namen nicht im aktiven Ruleset als Required Status Checks eingetragen sind, verhindern sie einen Merge nicht automatisch.
