#!/usr/bin/env bash
# One-time, fail-closed VPS bootstrap for the root-owned Pulse CI verifier.
# This script only fast-forwards the source checkout and installs trusted helpers.
# It deliberately does not stop, build, start, restart, or otherwise touch containers.
set -Eeuo pipefail

EXPECTED_SHA="\${1:-}"
REPO_DIR="\${2:-/opt/pulse/Pulse}"

log() { printf '[pulse-ci-gate-remote-bootstrap] %s\n' "$*"; }

if [[ ! "$EXPECTED_SHA" =~ ^[0-9a-f]{40}$ ]]; then
    log "ABBRUCH: Erwartet wird eine vollständige Commit-SHA."
    exit 2
fi
if [[ "$(id -u)" != "0" ]]; then
    log "ABBRUCH: Der SSH-Benutzer muss root sein; der Installer legt root-eigene Helfer an."
    exit 1
fi
if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
    log "ABBRUCH: git und python3 müssen installiert sein."
    exit 1
fi

cd "$REPO_DIR"
export GIT_CONFIG_COUNT=1
export GIT_CONFIG_KEY_0=safe.directory
export GIT_CONFIG_VALUE_0="$(pwd -P)"

branch="$(git branch --show-current)"
if [[ "$branch" != "main" ]]; then
    log "ABBRUCH: Erwartet wird Branch main, gefunden: \${branch:-detached HEAD}."
    exit 1
fi

unexpected="$(git status --porcelain | grep -v '^?? assets/support_wait\.mp3$' || true)"
if [[ -n "$unexpected" ]]; then
    log "ABBRUCH: Unerwartete lokale Änderungen vorhanden; nichts wird überschrieben."
    git status --short
    exit 1
fi

log "Hole main von GitHub."
git fetch --quiet origin main
main_sha="$(git rev-parse origin/main)"
current_sha="$(git rev-parse HEAD)"

if [[ "$main_sha" != "$EXPECTED_SHA" ]]; then
    log "ABBRUCH: origin/main ($main_sha) stimmt nicht mit dem freigegebenen SHA ($EXPECTED_SHA) überein."
    exit 1
fi
if ! git merge-base --is-ancestor "$current_sha" "$EXPECTED_SHA"; then
    log "ABBRUCH: Der VPS-Checkout ist kein Vorfahr des freigegebenen Commits; kein Reset und kein Force-Update."
    exit 1
fi

if [[ "$current_sha" != "$EXPECTED_SHA" ]]; then
    log "Aktualisiere nur den Git-Checkout per Fast-Forward: $current_sha -> $EXPECTED_SHA"
    git merge --ff-only "$EXPECTED_SHA"
fi

[[ "$(git rev-parse HEAD)" == "$EXPECTED_SHA" ]] || {
    log "ABBRUCH: Checkout-SHA nach Fast-Forward stimmt nicht."
    exit 1
}

log "Installiere root-eigenen Prüfer und Boot-Updater. Der Installer prüft CI erneut."
bash scripts/install_pulse_ci_gate.sh "$EXPECTED_SHA"

log "Bootstrap erfolgreich. Es wurde kein Docker-Container verändert."
