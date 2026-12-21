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
| Required Status Checks | **Leer (`[]`) – Merge-Sperre unvollständig** |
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

### 3.2 `Pulse Sicherheit & Abdeckung`

Workflow: `.github/workflows/security.yml`

Der Job `Required security gate (merge + deploy)` bewertet den Lockfile-Audit und die vollständige Testabdeckung. Beide stabilen Gate-Namen müssen im Ruleset verlangt werden, damit ein fehlender oder fehlgeschlagener Pflichtlauf das Mergen verhindert.

### 3.3 `Pulse Pull Request Quality`

Workflow: `.github/workflows/pull-request-quality.yml`

Der Check **PR-Titelkonvention, Syntax und automatische Einordnung**:

- erzwingt Conventional-Commit-PR-Titel, die auch als Release-Notiz-Überschriften verwendbar sind;
- ordnet Typ-, Bereichs- und Größenlabels anhand von Titel und geänderten Dateien zu;
- prüft geänderte `.mjs`-Dateien mit `node --check`, ohne sie auszuführen;
- läuft für Pull Requests gegen `main`, einschließlich Fork-PRs.

Die Metadatenautomation wird als `pull_request_target` aus dem vertrauenswürdigen Basisbranch ausgeführt. Sie lädt geänderte Dateien ausschließlich über die GitHub-API und führt keinen Pull-Request-Code aus.

### 3.4 Automatische Issue-Einordnung

Workflow: `.github/workflows/repository-automation.yml`

- synchronisiert Labels aus `.github/labels.json` und Meilensteine aus `.github/milestones.json`;
- weist neue Issues nur dann dem Repository-Eigentümer zu, wenn noch kein Assignee gesetzt ist;
- ordnet neue Issues dem Meilenstein **Backlog** zu, sofern keine Meilensteinentscheidung existiert;
- erkennt die Auswahl aus den Issue-Formularen und ergänzt Bereichs-/Typ-Labels;
- überschreibt keine bereits vorhandene Assignee- oder Meilensteinentscheidung.

### 3.5 Release-Veröffentlichung

Workflow: `.github/workflows/publish-release.yml`

Die Release-Automation läuft nur nach manueller Bestätigung auf `main`. Sie liest die einzige Versionsquelle `pulse_version.py`, verweigert doppelte Tags und verlangt erfolgreiche Push-CI für exakt denselben Commit. Anschließend entsteht ein Draft-Release mit den in `.github/release.yml` definierten Kategorien.

## 4. Deployment-Gate

Der VPS-Deployment-Workflow akzeptiert ausschließlich erfolgreiche Main-CI-Läufe für denselben Commit. Er prüft beide Workflow-Ergebnisse und verwendet den tatsächlich geprüften Commit-SHA. Ein grüner PR-Lauf ist noch keine Produktionsfreigabe; Deployment-Regeln und Freigabe bleiben maßgeblich.

## 5. Verwandte Dokumentation

- [GitHub-Release- und Versionsprozess](GITHUB_RELEASE_PROCESS.md)
- [Repository-Struktur](REPOSITORY_STRUKTUR.md)
- [Betriebshandbuch](BETRIEB.md)
