# Pulse – Funktionskatalog

Dieses Dokument ergänzt die kompakte Projektübersicht in der [README](../README.md). Es erklärt die wichtigsten Funktionsbereiche und ihre Abläufe etwas ausführlicher.

**Wichtig:** Welche Module aktiv sind, hängt von der jeweiligen Serverkonfiguration, den vergebenen Discord-Rechten und den Pulse-Berechtigungsprofilen ab. Die Beschreibung eines Moduls bedeutet nicht, dass es auf jedem Server automatisch aktiviert ist.

## 1. Dashboard und Zugriffsverwaltung

- **Discord-OAuth-Anmeldung:** Teammitglieder melden sich mit ihrem Discord-Konto an. Dashboard-Sitzungen werden signiert und serverseitig geprüft.
- **Rollenbasierte Bereiche:** Verwaltungsaktionen werden auf dem Server anhand der aktuellen Pulse-Teamrechte und der erforderlichen Discord-Berechtigungen autorisiert. Unbekannte oder nicht freigegebene Rechte werden verweigert.
- **Eigene Berechtigungsprofile:** Interne Dashboard-Zwischenrollen können vorhandenen Discord-Teamrollen zugeordnet werden. Sie verändern nicht automatisch die Discord-Rollen oder Serverberechtigungen.
- **Mobile Oberfläche:** Unter `/mobile` steht ein eigener mobiler Einstieg mit Teamliste, Schichtfunktionen und – abhängig vom Zugriffsprofil – Melonly zur Verfügung. Die mobile Ansicht verwendet dieselbe Sitzung und Autorisierung wie das Haupt-Dashboard.
- **Sitzungs- und Datenschutzkontrollen:** Sitzungen können zeitlich begrenzt und widerrufen werden. Das IP-Anmeldeprotokoll ist auf erfolgreiche Team-Dashboard-Anmeldungen begrenzt und nur für berechtigte Administratoren einsehbar. Einzelheiten stehen in [Backup-Recovery & IP-Audit](BACKUP_RECOVERY_AND_IP_AUDIT.md).

## 2. Teamverwaltung und Personalprozesse

### Teamübersicht und Dienstzeiten

Die Teamliste führt unter anderem Wochenstunden, tatsächlichen Dienststatus, Abmeldungen, Warnungen und den aktuellen Discord-Presence-Status zusammen. Schichten können gestartet, pausiert, fortgesetzt und beendet werden. Der Team-Kalender ergänzt die Übersicht um Termine und Besprechungen.

Eine hinterlegte Abmeldung und ein tatsächlicher Dienst sind getrennte Informationen: Eine Schicht kann auch während einer Abmeldung gestartet werden, ohne dass dadurch die Abmeldung automatisch beendet wird. Nicht bestätigte Activity Checks während einer aktiven Abmeldung lösen keine automatische Warnung aus.

### Activity Checks und Warnsystem

- Activity Checks arbeiten mit einem eingefrorenen Teilnehmer-Snapshot, damit die Teilnehmerbasis während eines laufenden Checks nachvollziehbar bleibt.
- Das Warnsystem unterstützt die Stufen 1 bis 5, Discord-Warnrollen und eine Rücknahme-Historie.
- Teamwarnungen können mit einer Laufzeit von 1 bis 365 Tagen konfiguriert werden. Abgelaufene Warnungen werden automatisch verarbeitet und die Warnrollen synchronisiert.
- Temporäre Einschränkungen werden aufgehoben, sobald keine aktiven Warnungen mehr bestehen. Gesonderte Probezeit-Regeln bleiben davon unberührt.

### Beförderungen und Personaländerungen

Beförderungen können eine Probezeit von drei oder sieben Tagen enthalten. Eine Warn während der Probezeit kann zur Rückkehr auf die vorherige Teamrolle führen; für Test-Supporter gelten gesonderte Regeln. Kritische Beförderungsabläufe können über ein Vier-Augen-Prinzip zusätzlich freigegeben werden.

Beim Rangwechsel ersetzt Pulse die konfigurierte Rangrolle und erhält andere Rollen. Team-Offboarding und Server-Kick sind getrennte Vorgänge: Ein Team-Kick entzieht Teamrollen, während ein tatsächlicher Server-Kick eine zusätzliche Freigabe durch eine andere berechtigte Führungskraft erfordert.

### Weitere Teamfunktionen

- Personalakten und Team-Timeline mit Verlauf und zugehörigen Informationen.
- Dienstplan, Aufgabenverwaltung und Teamziele.
- Team-News mit Lesebestätigung, Ideenboard und globaler Suche.
- Automatische Discord-Namenspräfixe anhand der festgelegten Pulse-Teamhierarchie. Manuelle Präfixe bleiben möglich.
- Schutzmechanismus gegen missbräuchliche massenhafte manuelle Warnungen. Bei wiederholtem Missbrauch werden Teamaktionen eingeschränkt und Vorfälle protokolliert; der Mechanismus führt nicht automatisch zu einem Server-Kick.

## 3. Recruiting und Bewerbungen

Das externe Bewerbungsportal ist unter `/apply` erreichbar. Der Zugriff wird beim Öffnen und erneut beim Absenden serverseitig geprüft. Bewerber müssen sich über Discord verifizieren und die konfigurierte Serverrolle besitzen.

Neue Bewerbungen werden in der Recruiting-Verwaltung angezeigt und können eine Benachrichtigung im festgelegten Recruiting-Kanal auslösen. Die weitere Rollenvergabe ist an den dokumentierten Bewerbungsablauf gebunden: Nach einer ersten Annahme wird zunächst die Bewerberrolle vergeben und zum verpflichtenden Gespräch eingeladen. Die Team-Einstiegsrolle folgt erst nach dem dokumentierten Gespräch.

Für unterschiedliche Laufbahnen gibt es Online-Eignungstests mit unterschiedlichen Anforderungen:

| Laufbahn | Fragen | Erforderliche Bewertung |
| --- | ---: | ---: |
| Low Team | 12 | 75 % |
| High Team | 22 | 82 % |
| Leitungsebene | 30 | 90 % |

Zusätzlich können Fallbeispiele zu IC-/RP- und Discord-Regelwerken Bestandteil der Auswahl sein. Die Bewertung erfolgt serverseitig.

## 4. Tickets und Voice-Support

### Pulse-Ticketsystem

Pulse stellt eigene Ticketpanels und eine Ticketübersicht bereit. Tickets können kategorisiert, priorisiert und Teammitgliedern zugewiesen werden. Berechtigte Teammitglieder können Fälle übernehmen, freigeben oder mit einem Pflichtgrund schließen. Transkripte und Fallinformationen werden im Pulse-System verwaltet.

Die bestehenden Discord-Ticketkanäle und Interaktionen bleiben nutzbar. Für das Pulse-Ticketsystem ist kein zusätzlicher externer Ticketbot erforderlich.

### Voice-Support

Der Voice-Support bündelt wartende Fälle in einem gemeinsamen Warteraum. Der Live-Status kann Öffnungszeiten, Warteschlange, laufende Gespräche und Bereitschaft anzeigen. Ein Supportfall kann übernommen, übertragen oder beendet werden; temporäre Sprachrechte und die Bereinigung nach dem Verlassen gehören zum Ablauf.

Eine gemeinsame Audiodatei legt die Wartemusik für den Sprach-Support und die automatischen Warteräume fest. Bei aktivierter Wartemusik läuft sie auch außerhalb der Supportzeiten und an Feiertagen in Schleife. Ohne eigene Datei spielt Pulse die mitgelieferte Lounge-Musik. Abschlussinformationen werden protokolliert.

Teammitglieder mit der konfigurierten Supportrolle können wartende Fälle auch außerhalb einer aktiven Dienstschicht übernehmen. Für die Fallübernahme müssen sie weiterhin einem geeigneten Support-Sprachkanal beitreten.

## 5. Moderation und Server-Schutz

### AutoMod

AutoMod kann unter anderem Spam bzw. Nachrichtenfluten, Massen-Erwähnungen, Discord-Einladungen sowie eigene Wort- und Domainfilter überwachen. Die Reaktion ist konfigurierbar. Im dokumentierten Standardablauf wird eine erste Regelverletzung gelöscht und per Direktnachricht verwarnt; eine Wiederholung innerhalb einer Stunde führt zu einem zehnminütigen Timeout.

Für die Spam-Erkennung benötigte Nachrichteninhalte werden nur kurzzeitig in einem begrenzten Arbeitsspeicher gehalten. Sie werden nicht dauerhaft gespeichert oder in Moderationsmeldungen ausgegeben. Im Pulse-Aktivitätsprotokoll werden Regel, IDs und Ergebnis ohne den Nachrichteninhalt dokumentiert.

### Anti-Nuke

Anti-Nuke überwacht ausgewählte Discord-Audit-Log-Ereignisse, etwa Massenbans und -kicks, Löschungen, kritische Rollenänderungen, Kanalberechtigungen, Webhooks und neu hinzugefügte Bots. Bei Erreichen einer konfigurierten Schwelle kann Pulse alarmieren und den verantwortlichen Akteur automatisch sperren. Serverinhaber, Pulse selbst und ausdrücklich freigestellte Nutzer oder Rollen können ausgenommen werden.

**Grenze:** Discord-Audit-Logs werden erst nach der ursprünglichen Discord-Aktion ausgewertet. Anti-Nuke verhindert die Aktion nicht im Voraus und kann gelöschte Inhalte oder Strukturen nicht automatisch wiederherstellen. Vor einer Aktivierung müssen Schwellen, Zeitfenster, Ereignisse und Vertrauensausnahmen sorgfältig geprüft werden.

### Weitere Schutzfunktionen

- **Honeypot:** Ein verbotener Schutzkanal kann auffällige Zugriffsversuche erkennen und eine konfigurierte Schutzreaktion auslösen.
- **Team-Schutz:** Erkennt auffällige massenhafte manuelle Warnaktionen und schützt Teamprozesse vor wiederholtem Missbrauch.
- **Audit:** Relevante Sicherheits- und Verwaltungsaktionen werden nachvollziehbar protokolliert.
- **Diagnose:** `/pulse-diagnose` prüft wichtige System-, Datenbank-, Rollen- und Kanalvoraussetzungen, ohne Teamdaten zu verändern.

AutoMod und Anti-Nuke sind standardmäßig deaktiviert. Sie benötigen eine bewusste Aktivierung und passende Discord-Berechtigungen.

## 6. Aufgaben, Schulungen und Zusammenarbeit

- **Pulse Suite:** bündelt unter anderem Teamakten, Dienstplan, Recruiting, Audit und Sicherheitsprüfungen.
- **Aufgaben und Inbox:** Aufgaben, persönliche Hinweise und Benachrichtigungen unterstützen die tägliche Teamarbeit.
- **Schulungen:** Schulungszuweisungen und Trainingsabläufe können innerhalb der Teamverwaltung organisiert werden.
- **Kalender und Besprechungen:** Termine mit Titel, Beginn/Ende, Kategorie, Ort und Beschreibung werden im Team-Kalender dargestellt.
- **Wiki und Wissensverwaltung:** Teamwissen kann zentral bereitgestellt und verwaltet werden.
- **Team-News:** Nachrichten können mit Lesebestätigungen veröffentlicht werden.

## 7. Auswertungen und Pulse Intelligence

Pulse stellt Auswertungen für Team- und Systemprozesse bereit. Dazu gehören Monatsberichte, CSV-/JSON-Exporte, Performance-Leaderboards sowie Übersichten zu Support, Aufgaben und Systemzustand. Live-Statistiken können Mitglieder, Boosts, Bots und Rollen über vorhandene Discord-Sprachkanäle darstellen.

**Pulse Intelligence** ist ein lokaler, regelbasierter Copilot. Er benötigt keine externe KI-API und umfasst:

- eine Systemübersicht mit Abhängigkeits- und Auswirkungsinformationen,
- rein lesende Was-wäre-wenn-Simulationen, zum Beispiel für Ticketlast, Team-Ausfälle und RAM-Auslastung,
- eine Workflow-Release-Sandbox mit JSON-Schema-Prüfung, ohne die geprüften Abläufe auszuführen.

Die Simulationen und die Sandbox sind keine eigenständige Freigabe oder Ausführung realer administrativer Aktionen.

## 8. Backups, Monitoring und Deployment

- **Backups:** Pulse kann SQLite- und JSON-Laufzeitdaten sowie weitere konfigurierte Dateien und Transkripte sichern. Backups werden mit Manifest und Prüfsummen validiert.
- **Restore:** Vor einer Wiederherstellung wird das Backup geprüft. Der Restore kann mit einer Vorschau und einer zusätzlichen Bestätigung ausgeführt werden. Isolierte Restore-Tests prüfen die Wiederherstellbarkeit, ohne Live-Daten zu verändern.
- **Recovery-Server:** Mitglieder können einen zusätzlichen Discord-OAuth-Zugang ausdrücklich und freiwillig freigeben. Die Funktion ist getrennt von der normalen Verifikation und vergibt auf dem Backup-Server ausschließlich die konfigurierte, geprüfte Bürgerrolle. Details: [Backup-Recovery & IP-Audit](BACKUP_RECOVERY_AND_IP_AUDIT.md).
- **Systemzustand:** Das Dashboard bietet ein Health-/Security-Center mit Informationen zu RAM, KI-Cache, Warteschlangen, Datenbanken und Hintergrundjobs.
- **VPS-Deployment:** Der dokumentierte Update-Dienst prüft neue GitHub-Stände auf einen sicheren Fast-Forward, sichert Runtime-Dateien, baut bei Codeänderungen neu und wartet auf einen Healthcheck. Die Laufzeitdaten bleiben getrennt vom Quellcode.

Die vollständigen Betriebsabläufe und Grenzwerte stehen im [Betriebshandbuch](BETRIEB.md) und in der [VPS-Deployment-Anleitung](../VPS_DEPLOYMENT.md).

## Verwandte Dokumentation

- [Betriebshandbuch](BETRIEB.md)
- [Security Hardening](SECURITY_HARDENING.md)
- [Datenlandkarte](DATENLANDKARTE.md)
- [Backup-Recovery & IP-Audit](BACKUP_RECOVERY_AND_IP_AUDIT.md)
- [Mobiles Dashboard](MOBILE_DASHBOARD.md)
- [Dokumentationsindex](README.md)
