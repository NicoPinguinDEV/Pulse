#!/usr/bin/env python3
"""Fail-closed verification that both required GitHub Actions workflows passed for one main commit.

This runs on the VPS before a fetched commit is installed. It uses only Python's standard library and
the public GitHub API; it never receives or stores a GitHub token. A missing, stale, incomplete or
unreachable result blocks the update.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


WORKFLOWS = (
    {
        "file": "python-syntax.yml",
        "label": "Pulse Quality and Security Checks",
        "required_jobs": (
            "Docker-Compose-Integration (read-only, /data, ohne Discord)",
            "Abhängigkeiten auf Sicherheitslücken prüfen",
            "Regressionstests mit der Python-Version des Images",
            "syntax",
            "Docker-Image bauen (wie auf dem VPS, ohne Push)",
            "E2E nötig? (Pfadfilter)",
            "Repository auf offengelegte Geheimnisse prüfen",
            "Required CI gate (merge + deploy)",
        ),
        "allowed_skipped_jobs": (
            "Dashboard-E2E (Playwright, lokal mit Fake-Login)",
            "Schichthistorie – 20.000 Einträge (JSON vs. SQLite)",
        ),
    },
    {
        "file": "security.yml",
        "label": "Pulse Sicherheit & Abdeckung",
        "required_jobs": ("Lock-Datei (Hashes) + pip-audit", "Required security gate (merge + deploy)"),
        "allowed_skipped_jobs": (),
    },
)


class VerificationError(RuntimeError):
    """The commit cannot be proven to have passed the production CI gates."""


def _get_json(url: str) -> dict:
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Pulse-VPS-CI-Gate",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read(2 * 1024 * 1024 + 1).decode("utf-8"))
    except HTTPError as exc:
        raise VerificationError(f"GitHub API antwortet mit HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError):
        raise VerificationError("GitHub API ist nicht erreichbar; Update wird sicherheitshalber blockiert.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise VerificationError("GitHub API lieferte keine gültige JSON-Antwort.") from None
    if not isinstance(payload, dict):
        raise VerificationError("GitHub API lieferte ein unerwartetes Antwortformat.")
    return payload


def _latest_push_run(repo: str, sha: str, workflow: dict) -> dict:
    url = (
        f"https://api.github.com/repos/{repo}/actions/workflows/{workflow['file']}/runs"
        f"?head_sha={quote(sha)}&event=push&per_page=100"
    )
    payload = _get_json(url)
    runs = payload.get("workflow_runs")
    if not isinstance(runs, list):
        raise VerificationError(f"{workflow['label']}: Workflow-Liste fehlt.")
    matching = [
        run for run in runs
        if isinstance(run, dict)
        and run.get("head_sha") == sha
        and run.get("head_branch") == "main"
        and run.get("event") == "push"
    ]
    if not matching:
        raise VerificationError(f"{workflow['label']}: kein Push-Lauf für diesen main-Commit gefunden.")
    run = max(
        matching,
        key=lambda item: (
            str(item.get("created_at") or ""),
            int(item.get("run_attempt") or 1),
            int(item.get("id") or 0),
        ),
    )
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise VerificationError(
            f"{workflow['label']}: neuester Push-Lauf ist nicht erfolgreich abgeschlossen "
            f"(Status: {run.get('status') or 'unbekannt'}, Ergebnis: {run.get('conclusion') or 'unbekannt'})."
        )
    return run


def _verify_jobs(repo: str, sha: str, workflow: dict, run: dict) -> None:
    run_id = run.get("id")
    if not isinstance(run_id, int) or run_id <= 0:
        raise VerificationError(f"{workflow['label']}: ungültige Workflow-Run-ID.")
    payload = _get_json(
        f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"
    )
    jobs = payload.get("jobs")
    if not isinstance(jobs, list) or payload.get("total_count", len(jobs)) > len(jobs):
        raise VerificationError(f"{workflow['label']}: Job-Ergebnisse fehlen oder sind unvollständig.")
    jobs_by_name = {
        job.get("name"): job
        for job in jobs
        if isinstance(job, dict) and isinstance(job.get("name"), str)
    }
    missing = [name for name in workflow["required_jobs"] if name not in jobs_by_name]
    if missing:
        raise VerificationError(f"{workflow['label']}: Pflichtjobs fehlen: {', '.join(missing)}.")
    allowed_skips = set(workflow["allowed_skipped_jobs"])
    failures = []
    for name, job in jobs_by_name.items():
        conclusion = job.get("conclusion")
        if conclusion == "success":
            continue
        if conclusion == "skipped" and name in allowed_skips:
            continue
        failures.append(f"{name} ({conclusion or job.get('status') or 'ohne Ergebnis'})")
    if failures:
        raise VerificationError(f"{workflow['label']}: nicht erfolgreiche Jobs: {', '.join(failures[:8])}.")
    for name in workflow["required_jobs"]:
        if jobs_by_name[name].get("conclusion") != "success":
            raise VerificationError(f"{workflow['label']}: Pflichtjob '{name}' ist nicht erfolgreich.")


def verify_commit(repo: str, sha: str) -> list[str]:
    """Require the latest push run and every required job for both CI workflows."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo or ""):
        raise VerificationError("Ungültiger GitHub-Repositoryname.")
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        raise VerificationError("Ungültige vollständige Commit-SHA.")
    verified = []
    for workflow in WORKFLOWS:
        run = _latest_push_run(repo, sha, workflow)
        _verify_jobs(repo, sha, workflow, run)
        verified.append(f"{workflow['label']} (Run {run['id']})")
    return verified


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="GitHub-Repository im Format owner/name")
    parser.add_argument("--sha", required=True, help="Vollständige Commit-SHA")
    args = parser.parse_args(argv)
    try:
        verified = verify_commit(args.repo, args.sha)
    except VerificationError as exc:
        print(f"CI-Sicherheitsprüfung fehlgeschlagen: {exc}", file=sys.stderr)
        return 1
    for item in verified:
        print(f"CI bestätigt: {item}")
    print(f"Commit {args.sha} hat beide erforderlichen CI-Workflows bestanden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
