# Pulse TeamOS

<p align="center">
  <img src="assets/pulse-team-os-banner.jpg" alt="Pulse TeamOS – Discord-Bot, Web-Dashboard und Teamautomatisierung" width="100%">
</p>

**Ein zentraler Arbeitsplatz für Discord-Teams – vom täglichen Dienst bis zur Administration.**

Pulse verbindet einen leistungsfähigen Discord-Bot mit einem webbasierten Team-Dashboard. Teamverwaltung, Recruiting, Tickets, Moderation, Automatisierung und Systembetrieb greifen dabei auf gemeinsame Abläufe und Daten zu.

Pulse bringt 20 eigene Discord-Emojis für Karten, Embeds und Bedienelemente mit. Beim Start lädt Pulse fehlende Icons aus `assets/discord_icons/` in die Discord-Anwendung und verwendet vorhandene Icons anhand ihrer `pulse_…`-Namen erneut. Kann Discord ein Icon gerade nicht bereitstellen, bleibt die Karte mit der vorhandenen Beschriftung oder dem Unicode-Symbol lesbar.

<p align="center">
  <a href="https://github.com/NicoPinguinDEV/Pulse/actions/workflows/python-syntax.yml">
    <img alt="Quality and Security Checks" src="https://github.com/NicoPinguinDEV/Pulse/actions/workflows/python-syntax.yml/badge.svg?branch=main">
  </a>
  <a href="https://github.com/NicoPinguinDEV/Pulse/actions/workflows/security.yml">
    <img alt="Security and Coverage" src="https://github.com/NicoPinguinDEV/Pulse/actions/workflows/security.yml/badge.svg?branch=main">
  </a>
</p>

<p align="center">
  <a href="#funktionen">Funktionen</a> ·
  <a href="#schnellstart">Schnellstart</a> ·
  <a href="#dokumentation">Dokumentation</a> ·
  <a href="#entwicklung--qualität">Entwicklung</a>
</p>

---

## Überblick

Pulse ist als gemeinsames TeamOS konzipiert: Der Discord-Bot übernimmt Interaktionen und Automatisierungen direkt auf dem Server. Das FastAPI-Web-Dashboard stellt Teammitgliedern, Führungskräften und Administratoren die passenden Verwaltungsoberflächen bereit.

**Die wichtigsten Ziele:**

- **Zentrale Verwaltung:** Teamprozesse und wichtige Informationen an einem Ort bündeln.
- **Nachvollziehbare Abläufe:** Kritische Aktionen, Freigaben und Änderungen protokollieren.
- **Sichere Berechtigungen:** Zugriffe serverseitig anhand der vorhandenen Team- und Discord-Rechte prüfen.
- **Zuverlässiger Betrieb:** Backups, Gesundheitsprüfungen, Monitoring und kontrollierte Deployments unterstützen.
- **Schrittweise Weiterentwicklung:** Bestehende Funktionen und Datenverträge schützen, statt sie durch große Komplettumbauten zu gefährden.

## Funktionen

| Bereich | Was Pulse bereitstellt |
| --- | --- |
| **Teamverwaltung** | Teamübersicht, Personalakten, Dienstzeiten, Schichten, Abmeldungen, Activity Checks, Warnungen, Beförderungen und On-/Offboarding. |
| **Recruiting** | Bewerbungsportal, laufbahnspezifische Eignungstests, Fallbeispiele, Recruiting-Übersicht und dokumentierte Bewerbungsgespräche. |
| **Tickets & Support** | Native Discord-Tickets, Zuständigkeiten, Prioritäten, Transkripte, Voice-Support mit Warteschlange und SLA-Übersichten. |
| **Moderation & Schutz** | Konfigurierbares AutoMod, Anti-Nuke, Honeypot-Schutz, Team-Schutzmechanismen und nachvollziehbare Audit-Einträge. |
| **Dashboard & Zusammenarbeit** | Discord-OAuth-Anmeldung, rollenbasierte Verwaltungsbereiche, mobile Teamansicht, Kalender, Team-News, Aufgaben, Inbox und Benachrichtigungen. |
| **Auswertung & Automatisierung** | Live-Serverstatistiken, Berichte, Exporte, Workflows, Performance-Übersichten und Pulse Intelligence. |
| **Betrieb & Sicherheit** | Systemstatus, Ressourcenüberwachung, Backup und Restore, Diagnose, Wiederherstellungstests und kontrollierte VPS-Deployments. |

Eine ausführlichere Beschreibung der Module, Abläufe und Sicherheitsgrenzen findest du im [Funktionskatalog](docs/FUNKTIONEN.md).

### Unterwegs im Spiel auf „Mein Pulse“

Unter **Mein Pulse → Unterwegs im Spiel** wählen Teammitglieder direkt IC oder OOC. Sie können eigene Fahrzeuge erstellen, in vorhandene Fahrzeuge einsteigen und wieder aussteigen. Ein Fahrzeugwechsel entfernt die eigene Person aus der alten Besatzung. Die Listen zeigen die Namen der aktuell eingetragenen Personen. **Abmelden** beendet den eigenen Status und entfernt die Person aus ihrer Besatzung.

Die Übersicht verwendet den bestehenden Dashboard-Zugang als Voraussetzung. Die IC/OOC-Auswahl und Fahrzeugbesatzungen werden auf Mein Pulse geführt und benötigen keine zusätzliche Einrichtung.

### Ingame-Dienst in Discord

Ein Administrator legt über `/dienst ingame-einrichten` die Discord-Rolle mit tatsächlichen Ingame-Rechten und einen privaten Anfragenkanal für die Discord-Dienstbefehle fest.

- `/dienst ic` und `/dienst ooc` wechseln den Status während einer laufenden Schicht. Ein neuer IC-Wechsel ist bei drei oder weniger berechtigten OOC-Kräften gesperrt. Pausierte Schichten zählen nicht mit. Pulse zeigt beim IC-Wechsel den Roblox-Nametag als kopierbaren Befehl für registrierte Roblox-Namen.
- `/dienst anfrage` speichert eine Anfrage und pingt die Ingame-Rolle. Berechtigte OOC-Kräfte übernehmen Anfragen über `/dienst anfrage-annehmen`. `/dienst anfragen` zeigt den Bearbeitungsstatus. Übernommene Anfragen können abgeschlossen oder wieder freigegeben werden. Ingame-Maßnahmen erfolgen im Spiel durch die zuständige Person.
- `/dienst fahrzeug-zuweisen` teilt zwei aktive Teammitglieder ein, eine Person mit Ingame-Rechten und einen Test-Supporter. `/dienst einsatzlage` zeigt die Besatzungen sowie die IC- und OOC-Übersicht. `/dienst fahrzeug-freigeben` löst die Zuweisung auf.
- Bei einem Wechsel auf einen zugeordneten BOCHUM-Rang vergibt Pulse auch die Teammitgliedsrolle, die Positionsebene und die passende Gruppenebene. Fehlende oder nicht verwaltbare Rollen werden vor dem Wechsel gemeldet.

### Besondere Funktionen

- **Pulse Intelligence:** lokaler, regelbasierter Copilot ohne externe KI-API. Dazu gehören Systemübersichten, Auswirkungen, rein lesende Was-wäre-wenn-Simulationen und eine Workflow-Sandbox mit Schema-Prüfung.
- **Mobiles Dashboard:** eigener mobiler Einstieg unter `/mobile`, der dieselbe Anmeldung, Rechteprüfung und Datenbasis wie das Haupt-Dashboard nutzt.
- **Backup & Wiederherstellung:** Sicherung zentraler Laufzeitdaten mit Manifest und Prüfsummen sowie Validierung und kontrolliertem Restore.
- **Zwei-Personen-Freigaben:** Kritische Personalaktionen können eine zusätzliche Freigabe erfordern.
- **Betriebsdiagnose:** Health-Endpunkt, Job-Überwachung, Ressourcenmessung und nachvollziehbare Systemmeldungen.

> **Sicherheitshinweis:** AutoMod und Anti-Nuke sind standardmäßig deaktiviert. Vor dem Aktivieren müssen Schwellenwerte, Ausnahmen, Alarmkanäle und die benötigten Discord-Berechtigungen geprüft werden. Anti-Nuke wertet Discord-Audit-Logs nach einer Aktion aus – es verhindert die ursprüngliche Aktion nicht und kann gelöschte Inhalte oder Strukturen nicht wiederherstellen.

## Technologie

| Komponente | Einsatz |
| --- | --- |
| Python | Anwendungslogik und Bot-Laufzeit |
| discord.py | Discord-Commands, Events und Interaktionen |
| FastAPI | Web-Dashboard und HTTP-Schnittstellen |
| SQLite / JSON | Lokale Persistenz der Laufzeitdaten |
| Docker | Reproduzierbare Container-Ausführung |
| GitHub Actions | Automatisierte Qualitäts-, Sicherheits- und Deployment-Prüfungen |

Das Produktionsimage verwendet die Python-Version, die im `Dockerfile` festgelegt ist (derzeit Python 3.15). Die Architektur ist ein gemeinsamer Prozess für Discord-Bot und Dashboard – kein Microservice-System.

## Schnellstart

### Voraussetzungen

- Python in der Version des aktuellen Dockerfiles
- Ein Discord-Bot mit den benötigten Gateway-Intents
- Eine Discord-Anwendung für OAuth2 und Dashboard-Anmeldung
- Eine öffentliche HTTPS-Adresse, wenn das Dashboard extern erreichbar sein soll

### 1. Repository herunterladen

```bash
git clone https://github.com/NicoPinguinDEV/Pulse.git
cd Pulse
```

### 2. Konfiguration vorbereiten

```bash
cp .env.example .env
```

Trage die Discord-Zugangsdaten und die benötigten Dashboard-Werte in `.env` ein. Wichtig:

- `DISCORD_TOKEN`, `DISCORD_CLIENT_ID` und `DISCORD_CLIENT_SECRET` müssen gesetzt werden.
- `DISCORD_REDIRECT_URI` muss exakt mit einer OAuth2-Redirect-URL im Discord Developer Portal übereinstimmen.
- `PUBLIC_BASE_URL` muss auf die öffentliche HTTPS-Adresse zeigen.
- `SESSION_SECRET` muss ein eigener, zufälliger Wert mit mindestens 32 Zeichen sein.

Eine vollständige Beschreibung der Variablen und Betriebsabläufe steht im [Betriebshandbuch](docs/BETRIEB.md). **Die echte `.env`-Datei, Tokens, Schlüssel, Datenbanken und Backups gehören niemals in Git.**

### 3. Abhängigkeiten installieren und starten

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Unter Windows PowerShell wird die virtuelle Umgebung mit `\.venv\Scripts\Activate.ps1` aktiviert.

Der Webserver wird gemeinsam mit dem Bot-Prozess gestartet. Für einen Betrieb hinter einem Reverse Proxy muss `PUBLIC_BASE_URL` auf die öffentliche HTTPS-Adresse zeigen.

### Docker / VPS

Für den Containerbetrieb:

```bash
docker compose up -d --build
```

Mit dem vorgesehenen HTTPS-Profil:

```bash
docker compose --profile https up -d --build
```

Für die Einrichtung eines Servers, sichere Updates, Backups und Rollbacks nutze die separate [VPS-Deployment-Anleitung](VPS_DEPLOYMENT.md). Für den laufenden Betrieb gibt es zusätzlich das [Betriebshandbuch](docs/BETRIEB.md).

## Dokumentation

Der Dokumentationsordner enthält Architekturunterlagen, Betriebsanleitungen, Sicherheitsprüfungen, Roadmaps und zahlreiche technische Phasenberichte.

**Der beste Einstieg ist der neue [Dokumentationsindex](docs/README.md).** Dort sind die wichtigsten Unterlagen nach Themen sortiert.

| Thema | Dokument |
| --- | --- |
| Architektur und technische Grenzen | [Architektur](docs/ARCHITECTURE.md) |
| Module und Ordnerstruktur | [Repository-Struktur](docs/REPOSITORY_STRUKTUR.md) |
| Betrieb und Diagnose | [Betriebshandbuch](docs/BETRIEB.md) |
| Installation auf einem VPS | [VPS Deployment](VPS_DEPLOYMENT.md) |
| Sicherheitskonzept | [Security Hardening](docs/SECURITY_HARDENING.md) |
| GitHub-Prüfungen und Quality Gates | [GitHub Quality Gates](docs/GITHUB_QUALITY_GATES.md) |
| Backup-Recovery und Datenschutz | [Backup-Recovery & IP-Audit](docs/BACKUP_RECOVERY_AND_IP_AUDIT.md) |
| Mobiles Dashboard | [Mobile Dashboard](docs/MOBILE_DASHBOARD.md) |
| Funktionsdetails | [Funktionskatalog](docs/FUNKTIONEN.md) |
| Einheitliche Projektbereiche | [Projektbereiche](docs/PROJEKTBEREICHE.md) |
| GitHub-Profil und Topics | [Repository-Profil](docs/REPOSITORY_PROFIL.md) |
| Strategische Planung | [Roadmap 2.0](docs/PULSE_ROADMAP_2_0.md) |
| Feature-Inventar | [Feature-Audit](docs/PULSE_FEATURE_AUDIT_177.md) |

**Wichtig bei Planungsunterlagen:** Roadmaps beschreiben Ziele und Backlogs, nicht automatisch bereits ausgelieferte Funktionen. Phasen- und Auditberichte dokumentieren einen bestimmten Prüfzeitpunkt. Vor Entscheidungen immer den jeweiligen Stand, den referenzierten Commit und den aktuellen Code prüfen.

## Entwicklung & Qualität

Vor einem Pull Request können die zentralen Prüfungen lokal ausgeführt werden:

```bash
python -m ruff check .
python -m compileall -q .
python tests/feature_smoke.py
python tests/smoke_test.py
python -m unittest discover -s tests -p 'test_*.py'
```

GitHub Actions führt automatisierte Prüfungen für Pushes und Pull Requests gegen `main` aus. Dazu gehören unter anderem:

- Python-Linting, Syntax-, Smoke- und Regressionstests
- Prüfung von Abhängigkeiten auf bekannte Sicherheitslücken
- Secret-Scanning der Repository-Historie
- Sicherheits- und Coverage-Prüfungen
- Separate Workflows für Performance-, Restore- und VPS-Themen

Die aktuellen Workflow-Ergebnisse findest du unter [GitHub Actions](https://github.com/NicoPinguinDEV/Pulse/actions).

### Architekturprinzipien

Pulse wird schrittweise zu einem besser modularisierten Monolithen weiterentwickelt. Bestehende Discord-Commands, URLs, Formfelder, Berechtigungen, Datenbankstrukturen und Importpfade werden nicht leichtfertig geändert. Refactorings sollen klein, überprüfbar und durch Regressionstests abgesichert sein.

Weitere Regeln stehen in [ARCHITECTURE.md](docs/ARCHITECTURE.md) und in den Projektleitlinien.

## Projektstruktur

| Pfad | Inhalt |
| --- | --- |
| `main.py` | Einstiegspunkt und Prozessstart |
| `webserver.py` | FastAPI-Kompositionspunkt und bestehende Laufzeitbindungen |
| `cogs/` | Discord-Commands, Events und Integrationen |
| `pulse_web/` | Fachlich gruppierte Dashboard-Routen |
| `pulse_shared/` | Gemeinsam genutzte Hilfsfunktionen und Services |
| `tests/` | Unit-, Regression-, Smoke- und Architekturtests |
| `docs/` | Architektur, Betrieb, Sicherheit, Planung und Anleitungen |
| `.github/workflows/` | Automatisierte CI-, Sicherheits- und Deployment-Abläufe |

## Daten und Datenschutz

Pulse speichert Laufzeitdaten lokal in SQLite-Datenbanken und JSON-Dateien. Diese Daten sind nicht Bestandteil des Quellcodes und gehören in eine geschützte Runtime-Ablage. Zugangsdaten, Session-Geheimnisse, Recovery-Schlüssel, Teamdaten, Bewerbungen, Ticket-Transkripte und Backups dürfen nicht in Commits, Issues oder Pull-Request-Kommentaren veröffentlicht werden.

Details zu Datenflüssen und Speicherorten findest du in der [Datenlandkarte](docs/DATENLANDKARTE.md).

---

<p align="center">
  <strong>Pulse TeamOS</strong><br>
  Discord-Bot · Web-Dashboard · Teamverwaltung · Automatisierung
</p>
