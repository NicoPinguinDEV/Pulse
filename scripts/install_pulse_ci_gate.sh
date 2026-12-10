#!/usr/bin/env bash
# One-time bootstrap for the root-owned, independent VPS CI verifier.
# Run only after reviewing the current main commit and confirming both CI workflows passed:
#   sudo bash scripts/install_pulse_ci_gate.sh <verified-full-main-sha>
set -Eeuo pipefail

EXPECTED_SHA="${1:-}"
REPO_DIR="${PULSE_REPO_DIR:-/opt/pulse/Pulse}"
CI_VERIFIER="/usr/local/sbin/pulse-verify-github-ci.py"
BOOT_HELPER="/usr/local/sbin/pulse-vps-boot-update.sh"

log() {
    printf '[pulse-ci-gate-bootstrap] %s\n' "$*"
}

if [[ "$(id -u)" != "0" ]]; then
    log "FEHLER: Diese einmalige Installation muss als root ausgeführt werden."
    exit 1
fi
if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
    log "FEHLER: git und python3 müssen installiert sein."
    exit 1
fi
if [[ ! "$EXPECTED_SHA" =~ ^[0-9a-f]{40}$ ]]; then
    log "FEHLER: Erwartet wird die vollständige, zuvor geprüfte main-SHA als erstes Argument."
    log "Aufruf: sudo bash scripts/install_pulse_ci_gate.sh <verifizierte-main-SHA>"
    exit 2
fi

cd "$REPO_DIR"
export GIT_CONFIG_COUNT=1
export GIT_CONFIG_KEY_0=safe.directory
export GIT_CONFIG_VALUE_0="$(pwd -P)"

branch="$(git branch --show-current)"
if [[ "$branch" != "main" ]]; then
    log "ABBRUCH: Erwartet wird der main-Branch, gefunden: ${branch:-detached HEAD}."
    exit 1
fi

status="$(git status --porcelain)"
unexpected="$(printf '%s\n' "$status" | grep -v '^?? assets/support_wait\.mp3$' || true)"
if [[ -n "$unexpected" ]]; then
    log "ABBRUCH: Lokale Änderungen vorhanden; zuerst manuell prüfen."
    git status --short
    exit 1
fi

if ! git fetch --quiet origin main; then
    log "ABBRUCH: GitHub konnte nicht abgefragt werden."
    exit 1
fi
head="$(git rev-parse HEAD)"
main_sha="$(git rev-parse origin/main)"
if [[ "$head" != "$main_sha" || "$head" != "$EXPECTED_SHA" ]]; then
    log "ABBRUCH: Checkout, angegebene SHA und origin/main stimmen nicht exakt überein. Nichts installieren."
    exit 1
fi

# This bootstrap is intentionally an explicit operator action. It verifies main before installing
# the reviewed verifier as a root-owned file, outside the application checkout and container mounts.
if ! python3 scripts/verify_github_ci.py --repo NicoPinguinDEV/Pulse --sha "$head"; then
    log "ABBRUCH: CI-Prüfung fehlgeschlagen; vorhandene root-eigene Helfer bleiben unverändert."
    exit 1
fi

install -o root -g root -m 755 scripts/verify_github_ci.py "$CI_VERIFIER"
install -o root -g root -m 755 scripts/pulse-vps-boot-update.sh "$BOOT_HELPER"
log "Root-eigener CI-Prüfer installiert: $CI_VERIFIER"
log "Root-eigener Boot-Updater installiert: $BOOT_HELPER"
log "Fertig. Es wurde weder Pulse gestoppt noch ein Container gebaut oder neu gestartet."
