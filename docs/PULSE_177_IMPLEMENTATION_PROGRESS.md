# Pulse 177 – Umsetzungsfortschritt

Re-Audit der 177 Funktionsanforderungen. Maßgeblich ist der Einzelstatus in `docs/PULSE_FEATURE_AUDIT_177.md`.
Regeln: kleine Blöcke, je Block ein Feature-Branch ab `main`, Verhaltenstests, Rechte-/Datenschutzprüfung, PR und CI. Keine Produktivdaten, Discord-Server oder VPS-Aktionen im Rahmen dieser Arbeit.

## Stand 2026-12-15 (Feature-Branch): 174 fertig / 3 teilweise / 0 offen

Die 177 Funktionen sind im Repository vorhanden; auf dem konsolidierten Feature-Branch erfüllen **174** die beschriebene Kernanforderung, **3** bleiben teilweise (#10, #70, #117). #4 ist durch die bereits auf `main` integrierte Autocomplete-Abdeckung vollständig. #123 ist mit der zentralen Vorlagenbibliothek für Bewerber, Tickets, Ankündigungen, Moderation und Welcome/Leave vollständig verbunden. #330 ergänzt gezielte Live-DOM-Updates ausgewählter Nur-Lese-Bereiche; #331 lokalisiert bekannte statische Modal-Texte mit exakten Übersetzungen. Der Zähler wird aus den Einzelzeilen mit `python tools/audit_counts.py` berechnet und durch `tests/test_feature_audit_counts.py` geprüft. Keine Live-Discord-Aktion, Produktivdatenänderung oder VPS-Änderung wurde vorgenommen.

## Block F – Zentrale Integration (Re-Audit)

Die Grundbausteine sind vorhanden und teilweise integriert. Ein Modul oder eine erreichbare API allein bedeutet noch nicht, dass jeder Bot- und Dashboard-Aufruf den gemeinsamen Ablauf nutzt.

| Schritt | Aktueller Befund | Audit |
|---|---|---|
| F1 | Ereignisvertrag `pulse_events` und Legacy-Klassifizierung sind vorhanden; fachliche Aufrufer sind nicht vollständig vereinheitlicht. | #116, #122, #125 |
| F2 | Inbox-Grenzen, sichere interne Links und `pulse_inbox_contract.deliver()` existieren; nicht jeder Legacy-Aufrufer nutzt die deduplizierte Domain-Zustellung. | #118, #119 |
| F3 | `pulse_policy` zentralisiert die Zuordnung von Aktionen zu Rechten für neue und ausgewählte bestehende Aktionen; ältere Inline-Prüfungen bleiben bestehen. | #120 |
| F4 | SSE und Cursor-Polling laufen mit serverseitigem Rechtefilter. Auf `/me` und dem zentralen Dashboard werden markierte Nur-Lese-Status-/Inbox-/Aktivitätsbereiche gezielt per DOM-Update ersetzt; andere Seiten behalten den sicheren Reload-Fallback. Geänderte Formulare und Navigationswechsel werden geschützt. Vollständige In-place-Abdeckung aller relevanten Bereiche fehlt noch. | #70, #117 |
| F5 | Aktionskarten haben Besitzer-, Einmaligkeits-, Ablauf- und erneute Rechteprüfung; sie werden für bestimmte Ankündigungs-/Termin-/Umfrageabläufe genutzt. Ältere Bestätigungsansichten sind nicht alle ersetzt. | #121 |
| F6–F8 | Zentrale Vorlagenverwaltung; Ticket-Schnellantworten, Ankündigungsformular und Bewerber-DM-Versand nutzen aktive Bibliotheksversionen. Bewerber-Editor synchronisiert neue Versionen; Legacy-Fallback bleibt. Moderationsgründe und Willkommens-/Abschiedstexte sind noch nicht durchgängig angebunden. | #123 |

## Stand auf main

Baseline ist `main` @ `47e08485` vom 14.12.2026. Die folgende Statussumme trennt den unveränderten Main-Stand von diesem Issue-Branch; die zusätzliche #4-Abdeckung liegt zur Prüfung im offenen PR. Einzelstatus und Belege stehen in `docs/PULSE_FEATURE_AUDIT_177.md`; `tools/audit_counts.py` zählt die 177 Zeilen und `tests/test_feature_audit_counts.py` prüft die Konsistenz.

| Status | Anzahl |
|---|---:|
| Fertig | 173 (174 mit konsolidiertem Branch) |
| Teilweise | 4 (3 mit konsolidiertem Branch) |
| Offen | 0 |

### Historischer Verlauf der Umsetzungswellen vom 13.11.2026

| Schritt | Fertig | Teilweise | Auditänderung | PR |
|---|---:|---:|---|---|
| Ausgangspunkt (`main` nach #239) | 88 | 89 | – | – |
| Fall-Beweise und Wiederholungshinweis | 90 | 87 | #14, #16 | #243 |
| Lockdown-Ablauf, Zweitfreigabe, Sicherheitsübungen | 92 | 85 | #20, #21 | #244 |
| Dienstplanung und Dienstabdeckung | 94 | 83 | #83, #85 | #242 |
| Schicht-Erinnerungen | 95 | 82 | #86 | #245 |
| Zertifikate und Auffrischung | 97 | 80 | #109, #110 | #240 |
| Ticketlast-Prognose | 98 | 79 | #127 | #241 |
| Prüferzuweisung und unabhängige Bewertung | 100 | 77 | #96, #97 | #247 |
| Kanban-Bewerbungspipeline | 101 | 76 | #95 | #248, #249 (gemergt) |
| Interview-Kalender (#99) | 102 | 75 | #99 | inzwischen gemergt |

Diese Zahlen sind historische Zwischenstände der damaligen Merge-Welle und nicht der aktuelle Auditstatus. Die späteren PRs #254–#269 brachten die weiteren Funktionsblöcke auf `main`; das vorliegende Re-Audit korrigiert die überoptimistische Einstufung einzelner Integrationspunkte.

## Verbleibende Arbeit nach dem Re-Audit

1. **#10 Mehrsprachigkeit:** Bekannte statische Modal-Titel, TextInput-Beschriftungen und Platzhalter werden bereits lokalisiert. Weitere Bot-Antworten, Buttons und Dashboard-Texte müssen schrittweise über den Locale-Katalog geführt werden.
2. **#70/#117 Live-Synchronisierung:** gezielte In-place-Aktualisierung ist für ausgewählte Nur-Lese-Bereiche auf `/me` und dem zentralen Dashboard umgesetzt. Weitere relevante Ansichten müssen schrittweise markiert werden; ungespeicherte Formulare und Navigationswechsel bleiben geschützt.

## Hinweise für die Weiterarbeit (Technik)

- Konflikte beim Mergen treten fast immer in `CHANGELOG.md`, `ruff.toml`, `docs/ROUTEN.md`, `docs/routen_snapshot.json`, `docs/DATENLANDKARTE.md` und den Zahlen des Audits auf: Dokumente aus `main` nehmen, mit `python tools/route_map.py` und `python tools/data_map.py` neu erzeugen und die Audit-Zählung aus den Zeilen neu berechnen.
- Tests, die `cogs.pulse_suite` berühren, müssen `pulse_suite.DB_PATH` auf ein Temp-Verzeichnis setzen **und** `pulse_suite.init_db()` aufrufen (`register_routes()` kehrt zurück, wenn ein früherer Test die Routen schon registriert hat); sonst legt die CI-Prüfung „keine Laufzeitdateien im Checkout“ Alarm.
- Lokal unter Windows scheitern 2 Tests in `tests/test_privacy.py` (`RetentionTests`) an Temp-Dateisperren; Linux-CI ist maßgeblich.
- `pulse_ultimate.py` und `webserver.py` stehen nicht in der Ruff-Liste (`ruff.toml`); neue Module dort eintragen.

## Zuletzt abgeschlossene Implementierungsblöcke

- **PR #214 – Locale-Grundlage (#10):** per Nutzer gespeicherte Sprache Deutsch/Englisch/Auto, Locale-Auflösung und Übersetzungsbausteine; `/profil` und `/pulse-hilfe` verwenden die Übersetzungen. Weitere Commands, Modals und Dashboard-Texte bleiben Arbeit.
- **PR #215 – AutoMod-Fehlalarmfeedback (#25):** echte AutoMod-Ereignisse können mit Begründung geprüft und als Fehlalarm markiert werden; persistente Guild-Isolation, Audit und private Moderationsbefehle. Keine automatische Sanktionsrücknahme oder Regeländerung.
- **PR #216 – Ticketreferenz-Autocomplete (#4):** verknüpfte Ticketreferenzen werden bei der passenden Eingabe vorgeschlagen; gleiche Guild und Rechte werden geprüft. Die allgemeine Autocomplete-Abdeckung bleibt teilweise.
- **PR #217 – Community-Vorschläge und Feedback (#45/#46):** Discord-Modal, anonyme/namentliche Einreichung, Dashboard-Prüfung, Freigabe, Abstimmung und Ergebnisübersicht; Vorschläge und allgemeines Feedback werden getrennt gehalten.
- **PR #218 – Notfallhandbuch (Issue #164):** Incident-Rollen, Schweregrade, Erstreaktion, sichere Restore-/Rollback-Abfolge und Regressionstests.
- **PR #219 – Spielermeldungen (#49):** strukturierte Discord-Meldung, optionale Belege, private Statusabfrage, Dashboard-Bearbeitung und personenbezogener Export für die relevanten Rollen.

Alle sechs PRs wurden gemergt. Für die Feature-PRs #215, #217 und #219 liefen beide erforderlichen Qualitäts-/Sicherheitsworkflows erfolgreich; #217 und #219 erreichten jeweils zusätzlich die vollständige Regression- und Coverage-Prüfung. Diese CI-Ergebnisse ersetzen keine manuelle Abnahme auf dem Live-Discord-Server.

## Block 1 – Workflow-System (#144, #145, #148, #149)

- Branch: `feature/workflow-versioning-retries-approvals` · PR #202 · CI vollständig grün (Commit `b355de3`)
- Dateien: `pulse_workflows.py` (neu), `pulse_automation_rules.py`, `pulse_ultimate.py`, `tests/test_workflow_engine.py` (neu),
  `docs/ROUTEN.md`, `docs/routen_snapshot.json`, `docs/DATENLANDKARTE.md`, `CHANGELOG.md`, `ruff.toml`
- Neue Tabellen in `pulse.db`: `ultimate_automation_versions`, `ultimate_automation_retries`, `ultimate_automation_approvals`
  (wie alle `ultimate_*`-Tabellen im Komplett-Backup der Datei enthalten, nicht im JSON-Export).
- Neue Routen (alle nur für Führungskräfte, Sicherheits-Automationen nur für Administratoren):
  `GET /ultimate/automations/{id}/versions`, `POST …/versions/{version}/restore`,
  `POST /ultimate/automations/approvals/{id}/decide|cancel`, `POST /ultimate/automations/retries/{id}/resume|cancel`
- Entscheidungen:
  - Wiederholungen sind je Automation abschaltbar und standardmäßig aus – bestehende Automationen verhalten sich unverändert.
  - Ein Schritt wird vor der Ausführung als „läuft“ gespeichert. Nach einem Absturz wird er nicht automatisch wiederholt
    (höchstens einmal), sondern wartet in der Dead-Letter-Liste auf eine Person.
  - Der Notfall-Lockdown wird nie automatisch wiederholt.
  - Wiederherstellen einer Version pausiert die Automation.
- Bekannte Einschränkungen: Freigabe nur im Dashboard (kein Discord-Button); Freigabe gilt für den ganzen Lauf;
  Legacy-JSON-Automationen ohne Schrittliste werden nicht wiederholt.

## Block 2 – Lokale Zusammenfassungen (#36, #134, #135)

- Branch: `feature/local-summaries` (baut auf Block 1 auf, weil beide dieselben Audit-Dateien ändern; PR #203 gegen `main`)
- Dateien: `pulse_summaries.py` (neu), `cogs/ticket_tools.py`, `pulse_pro.py`, `webserver.py`, `tests/test_summaries.py` (neu)
- Neue Route: `GET /ticket/{ticket_id}/summary` (nur `can_manage_tickets`)
- Keine neue Tabelle, keine Datenmigration. Zusammenfassungen werden nicht gespeichert, außer jemand legt sie bewusst als interne Ticketnotiz ab.
- Behobener Fehler: In `cogs/ticket_tools.py` standen Zeilenumbrüche doppelt maskiert; Discord zeigte sie als Text. Mit Regressionstest.
- Einschränkungen: letzte 100 Textnachrichten; Bewerbungsübersicht nur im Dashboard.

## Block 3 – Gespeicherte Filter (#61)

- Branch: `feature/saved-views` (baut auf Block 2 auf; PR gegen `main`)
- Dateien: `pulse_views.py` (neu), `pulse_db.py`, `pulse_ticket_center.py`, `pulse_ultimate.py`, `webserver.py`,
  `tests/test_saved_views.py` (neu), `tests/test_permission_sweep.py`
- Neue Tabelle `dashboard_saved_views` in `pulse.db`, in `pulse_db.TABLES` (JSON-Backup und Restore getestet), im Personenexport über `user_id`.
- Neue Routen: `POST /me/views/save`, `POST /me/views/{view_id}/delete` (persönliche Aktionen, nur eigene Ansichten).
- Eine Ansicht ist nur ein Link auf eine Seite aus einer festen Liste; die Rechteprüfung der Seite bleibt maßgeblich.
- `/ultimate/team` filtert jetzt serverseitig nach Name und Status.

## Block 4 – Kernfunktionen 17, 69, 80, 82, 84 und 128 (PR #205–#210)

Alle sechs zuvor offenen Funktionen wurden in einzelnen Branches umgesetzt, mit Verhaltenstests ergänzt und in main gemergt:

- **PR #205 / #17 – AutoMod-Testmodus:** Live-Nachrichten werden nur simuliert; keine Sanktion, kein Löschen und keine DM. Getrennte Testtreffer und Regressionstests.
- **PR #206 / #69 – benutzerdefinierte Ansichten:** Bis zu acht persönliche „Mein Pulse“-Layouts mit Widget-Sichtbarkeit, Reihenfolge und 1-/2-Spalten-Anordnung.
- **PR #207 / #80 – Kompetenzmatrix:** Rollenbezogene Schulungsnachweise und Qualifikationsstufen; nur Führungskräfte, keine Selbsteinstufung.
- **PR #208 / #82 – Arbeitslastverteilung:** Unzugewiesene Aufgaben werden anhand gewichteter Aufgaben- und Ticketlast verteilt; bestehende Zuweisungen bleiben erhalten.
- **PR #209 / #84 – Schichttausch:** Antrag, Peer-Bestätigung und Leitungsfreigabe; atomare Konfliktprüfung und Datenschutzexport.
- **PR #210 / #128 – Personalbedarfsprognose:** Sieben-Tage-Planungsansicht auf Basis historischer Ticket-Eingänge und bestehender Schichten.

## Block 5 – Support-Kapazität (#40)

- Branch: feature/ticket-capacity-alerts · PR #211 · am 11.11.2026 gemergt.
- Die Ticket-Zentrale zeigt Führungskräften offene Tickets je Bearbeiter, prioritätsgewichtete Last und Warnungen am konfigurierten Kapazitätslimit.
- Verhaltenstests sichern Guild-Trennung, Prioritätsgewichtung, Manager-Sichtbarkeit und Ausschluss geschlossener/unzugewiesener Tickets.
- Keine neue Tabelle, keine Migration, keine automatische Zuständigkeitsänderung.

## Block 6 – Überfälligkeits-Eskalation und Wiederöffnen (#27, #28, #35)

- Branch: feature/ticket-escalation-reopen-window · PR #212 · am 11.11.2026 gemergt.
- #28: Zweite Eskalationsstufe an die Ticket-Führung, wenn eine Erinnerung folgenlos bleibt; standardmäßig aus, einmalig, mit Inbox, Historie und Audit.
- #35: Konfigurierbares Wiederöffnungsfenster, serverseitig geprüft; nach Wiederöffnung beginnt die Wartezeit für Erinnerungen und Triage neu.
- #27 war bereits auf main umgesetzt und durch die vorhandenen Kategorie-SLA-Tests belegt.
- Änderungen bleiben standardmäßig deaktiviert und benötigen Admin-Konfiguration; es gibt keine automatische Sanktion.

## Block 7 – Zuteilung ohne Abgemeldete (#26)

- Branch: feature/ticket-assignment-absences · PR #213 · am 11.11.2026 in main gemergt (Merge-Commit c443528).
- Die optionale automatische Zuteilung liest abmeldungen.db nur lesend und überspringt Personen, deren Abmeldung heute gilt (Europe/Berlin).
- Keine neue Einstellung, Route, Tabelle oder Migration. Fehlt die Abmeldungsdatenbank oder ist sie nicht lesbar, bleibt das bisherige sichere Verhalten erhalten.
- 12 Verhaltenstests decken Tagesgrenzen, Altformate, Guild-Trennung, ungültige Daten, fehlende/beschädigte DB und fehlenden Schreibzugriff ab.
- Damit ist der Support-Bereich #26–#40 auf main vollständig: 15 / 0 / 0.

## Block 8 – Notfallhandbuch (#164)

- Branch: feature/pulse-incident-runbook-164 (dieser Branch).
- Neues Handbuch: docs/PULSE_NOTFALLHANDBUCH.md.
- Enthält Rollen/Verantwortlichkeiten, Schweregrade P1–P4, Eskalationsregeln, 15-Minuten-Erstreaktion, Incident-Protokollvorlage, lesende Diagnosebefehle, Healthcheck-Anforderungen, sichere Restore-/Rollback-Abfolge, Credential-/Datenschutzvorfälle, Wiederanlauf- und Abschlusschecklisten.
- Neue Regressionstests: tests/test_incident_runbook.py (sieben Tests für Rollen/Eskalation, Erstreaktion, korrekte VPS-Kommandos, Healthcheck-Flags, Restore-Freigaben, Secret-Schutz und Abschluss).
- ruff.toml nimmt die Testdatei in die konservative Lint-Liste auf.
- Audit #164 wird in diesem Branch auf Fertig gesetzt. Der Branch-Zähler ist 74 fertig / 102 teilweise / 1 offen; main bleibt bis zum Merge bei 73 / 103 / 1.
- Keine Änderung an Laufzeitdaten, Discord-Produktivserver, VPS, Secrets oder Deployment-Konfiguration.

## Block 10 – Datenschutzanfragen (#171)

- Branch: `feature/privacy-requests-171` ab `main` @ `f0b9e7c` (unabhängig von Block 9 / PR #232; beide ändern nur die Zählerzeilen dieser Dokumente – beim zweiten Merge Zähler addieren).
- Dateien: `pulse_privacy_requests.py` (neu, Fachlogik), `pulse_privacy_requests_web.py` (neu, Dashboard), `cogs/privacy_requests.py` (neu, Discord), `pulse_db.py` (zwei Tabellen + `TABLES`), `pulse_retention.py` (Verlauf im Personenexport), `pulse_admin.py` (Übersichtskarte auf `/admin/privacy`), `pulse_command_help.py`, `webserver.py` (Registrierung), `tests/test_privacy_requests.py` (neu, 18 Tests), `ruff.toml`, generierte Landkarten.
- Neue Tabellen in `pulse.db`: `privacy_requests`, `privacy_request_events` – im JSON-Backup (`pulse_db.TABLES`, Roundtrip getestet), im Komplett-Backup (ganze Datei) und im Personenexport (Anfragen über `user_id`, Verlauf über die eigenen Anfrage-IDs).
- Neue Routen (alle nur Administratoren, jede Änderung im Audit-Log): `GET /admin/privacy/requests`, `POST …/create`, `GET …/{id}` (optional `?scan=1` für die lesende Datenbestandsprüfung), `POST …/{id}/status|assign|extend|note`.
- Neue Discord-Befehle: `/datenschutz-anfrage` (nur für sich selbst, ephemer) und `/datenschutz-status` (nur eigene Anfragen); Deutsch/Englisch über `pulse_i18n.get_locale`.
- Entscheidungen: Frist 30 Tage ab Eingang, einmal bis 60 Tage mit Begründung verlängerbar; Überfälligkeit wird berechnet, nicht gespeichert; Abschluss/Ablehnung nur mit dokumentiertem Ergebnis; je Person und Art eine offene Anfrage, höchstens drei offene; Zuständig nur Serverinhaber/Discord-Administratoren; keine automatische Änderung oder Löschung von Daten.
- Einschränkungen: Texte des neuen Cogs liegen lokal im Cog (keine Änderung an `pulse_i18n.py`, um Konflikte mit PR #222 zu vermeiden); keine Identitätsprüfung über Discord hinaus – die Leitung dokumentiert sie bei Bedarf als Notiz.
## Block 9 – Moderationsstatistik (#24)

- Branch: `feature/moderation-statistics-24` ab `main` @ `f0b9e7c`.
- Bestandsaufnahme 12.11.2026: PR #221–#228 (Features #15, #18, #19, #23, #43, #52, #55, #57) und #229/#230 (Dependabot) offen; diese Funktionen werden hier nicht parallel bearbeitet.
- Dateien: `pulse_mod_stats.py` (neu), `webserver.py` (zwei neue Routen hinter der Fallakte), `pulse_admin.py` (Navigation), `tests/test_mod_stats.py` (neu), `ruff.toml`, generierte Landkarten.
- Neue Routen: `GET /mod-cases/stats`, `GET /mod-cases/stats.csv` – gleiche Rechteprüfung wie `/mod-cases` (Admin oder Kick-/Ban-Moderationsrecht), CSV-Export wird auditiert.
- Keine neue Tabelle, keine Migration, keine Schreibzugriffe. Quellen: `mod_cases`, `events` (AutoMod-Maßnahme/-Testtreffer), `automod_false_positive_feedback`.
- Entscheidungen: Quoten ohne Datenbasis werden als „–“ angezeigt statt 0 %; Testtreffer und `simulation`-Ereignisse zählen nie als Maßnahme; Zeilen fremder Guilds oder mit unlesbaren Zeitstempeln werden ignoriert; je Quelle höchstens 20 000 Zeilen (RAM-Budget).
- Einschränkungen: Einspruchskennzahlen erst nach Merge von PR #225; Teamwarnungen und `/ultimate/cases` sind getrennte Fachakten (#11/#12) und nicht Teil dieser Bürger-Moderationsauswertung; kein Discord-Command (vermeidet Konflikt mit PR #225 in `cogs/mod_cases.py`).

## Block 12 – Fallreferenzen und Gesamtverlauf (#11, #12)

- Branch `feature/unified-case-history-11-12`. Baut auf #236 → #235 auf, weil alle drei dieselben Zählerzeilen ändern. Alle drei PRs sind inzwischen gemergt; die Zähler oben werden aus den Audit-Zeilen neu gezählt.
- Neu: `pulse_case_registry.py` (rein lesend), `GET /mod-cases/verlauf` (Dashboard, Link auf `/mod-cases`), `/mod verlauf` und `/mod fall` (Discord, privat). `/mod akte` bleibt unverändert und erhält nur einen Hinweis.
- Quellen: `mod_cases` + `mod_case_appeals`, `ultimate_cases` + `ultimate_case_events`, `warns_list` in `team_data.json`, `ai_moderation_cases.json`. Keine neue Tabelle, keine Migration, keine zweite Datenhaltung, kein neuer Job, Backup unverändert.
- Rechte wie die bestehenden Ansichten (fail-closed, nur echte Booleans):
  - BM/KI: `is_admin`, `can_moderate_kicks` oder `can_moderate_bans`
  - TW: `can_warn`
  - TF: `can_promote`
  - Ohne eines dieser Rechte gibt es 403 bzw. eine private Absage, und keine Quelle wird gelesen.
  - Unbekannte und nicht erlaubte Referenzen geben dieselbe Antwort, es gibt also keine ID-Aufzählung.
  - Kein Autocomplete.
- Einsichten werden im Audit-Log festgehalten („Fall-Gesamtverlauf eingesehen“).
- Entscheidungen:
  - Verknüpfung nur über die gespeicherte Discord-ID.
  - Teamwarn-Zeiten (`dd.mm.YYYY HH:MM`) werden als Europe/Berlin gelesen (inkl. Sommerzeit), naive ISO-Zeiten als UTC.
  - Ereignisse ohne lesbare Zeit stehen am Ende.
  - Doppelte Alt-Warn-IDs werden nicht aufgelöst.
  - Nachrichteninhalte (KI), Fallbeschreibungen und Ereignisdetails (TF) bleiben in der jeweiligen Akte.
  - Alt-Warnungen ohne ID werden übersprungen und nicht gespeichert.
- #12 → Fertig. #11 bleibt Teilweise: Typisierte Referenzen sind kein gemeinsamer Nummernkreis. Echte Vereinheitlichung braucht eine freigegebene Schema-/Datenänderung.

## Block 11 – Spieler-Selbstservice (#55)

- Branch: `feature/self-service-rsvp-55`. Baut auf `audit/177-reconciliation` (PR #235) auf, weil beide dieselben Zählerzeilen ändern.
- Dateien: `pulse_ultimate.py`, `cogs/pulse_pro.py`, `tests/test_player_self_service.py`, generierte Karten (`docs/ROUTEN.md`, `docs/JOBS_UND_RECHTE.md`, nur Zeilennummern), `CHANGELOG.md`.
- `pulse_ultimate.set_calendar_rsvp()` übernimmt die Prüf- und Schreiblogik der Dashboard-Route `POST /ultimate/calendar/{id}/rsvp`. Die Route ruft sie auf; HTTP-Codes (400/404) und Verhalten bleiben gleich. `RSVP_EVENT_KINDS` ersetzt zwei doppelte Literale.
- Neue Discord-Befehle (alle privat):
  - `/event-rueckmeldung`: Autovervollständigung nur für kommende RSVP-Termine. Rechte wie im Dashboard (`can_view_dashboard` oder Admin), sonst kein Schreibzugriff und keine Vorschläge. Nur für Termine, die noch nicht begonnen haben. Audit über `pulse_ultimate.audit` mit dem Zusatz „(Discord)“.
  - `/selbstservice`: Tickets, Termine und Benachrichtigungen; jeder Teil fällt einzeln aus.
- Keine neue Tabelle, keine Migration, keine neue Route, kein neuer Hintergrundjob. Backup und Export sind unverändert, weil nur vorhandene Tabellen beschrieben werden.
- Ergebnis: #55 → Fertig (87 / 90 / 0).

## Prüfstand 13.11.2026 – Abgleich nach Merge-Welle (Branch `audit/177-reconciliation`)

- Referenz: `main` @ `6c9ff85`; beide Pflicht-Workflows auf diesem Commit erfolgreich.
- Widerspruch behoben: Kopfzeile nannte 78/99, Gesamt- und Bereichsübersicht 80/97; die Einzelzeilen ergaben 80/97, berücksichtigten aber PR #221–#228 noch nicht.
- Gegen Code und Tests geprüft und auf **Fertig** gesetzt: #15 (PR #225), #18 (PR #223), #19 (PR #224), #23 (PR #221), #43 (PR #226), #52 (PR #228).
- Bleiben **Teilweise**: #55 (PR #222 liefert nur lesende Selbstservice-Ansichten; Aktionen und gebündelte Übersicht fehlen), #57 (Reihenfolge/Drag-and-drop vorhanden; Widget-Größen und frei definierbare Widgets fehlen).
- Zeilen #24 und #171 verweisen jetzt auf die gemergten PRs #232/#233 statt auf Branches.
- Lokal unter Windows ausgeführt: 135 Tests der betroffenen Module, davon 2 Fehler in `tests/test_privacy.py` (`RetentionTests`) durch `WinError 32` beim Aufräumen der temporären `pulse.db` – bekannte Windows-Dateisperre, auf Linux-CI grün. Die Log-Zeile `AttributeError … 'msg'` bei `GET /ultimate/calendar` stammt aus dem Redirect-Folgen im RSVP-Test mit einem Minimal-Mock und betrifft keinen Produktivpfad.
- Ergebnis: **86 fertig / 91 teilweise / 0 offen**.

## Prüfstand 12.11.2026 – Merge-Welle #221–#233

- Gemergt: #221 (Webhook-Überwachung, #23), #222 (Spieler-Selbstservice, #55), #223 (AutoMod-Ausnahmen, #18), #224 (Raid-Alarmstufen, #19), #225 (Einsprüche, #15), #226 (Event-Erinnerungen, #43), #227 (Widget-Anordnung, #57), #228 (Ankündigungsplanung, #52), #229 (fastapi 0.162.2 inkl. Lock-Hashes), #231 (kaputte Tests auf main, Compose-Log-Race), #232 (#24), #233 (#171).
- Nicht gemergt: #230 (davey 0.2.0) – inkompatibel mit discord.py 2.7.1 (DAVE-Transitions), Begründung im PR.
- Nach der Merge-Welle: `delivery_loop` aus #228 mit `@tracked` versehen, Routenkarte/Jobs-Liste neu erzeugt, Zähler auf 80 / 97 korrigiert.
- Erledigt am 13.11.2026 (siehe „Prüfstand 13.11.2026“).

## Prüfstand 11.11.2026 – nach PR #214 bis #219

- `main` = `75555c79f942de700ad4a48c53d43fa8fce591b5`.
- PR #214, #215, #216, #217, #218 und #219 sind geschlossen und gemergt.
- Die Auditdatei wurde gegen diesen Main-Stand aktualisiert: 78 fertig / 99 teilweise / 0 offen.
- #10 bleibt teilweise: Locale-Grundlage vorhanden, noch nicht alle Antworttexte lokalisiert.
- Historischer Zwischenstand vom 11.11.2026: #4 war teilweise. Die abschließende Verdrahtungsprüfung vom 14.12.2026 deckt alle geprüften Teammitglied-, Ticket-, Fall-, Aufgaben- und Kategorieparameter ab.
- #25, #45, #46 und #49 sind durch die gemergten Implementierungen und Tests fertig.
- Keine Änderungen an VPS, Live-Discord oder Produktivdaten.

## Nächste Arbeitspakete

1. **#10 Mehrsprachigkeit vervollständigen:** weitere häufig verwendete Bot-Antworten, Modals, Buttons und Dashboard-Texte lokalisieren.
2. **Moderation #11, #12, #14, #16, #20, #21:** gemeinsame Fall-IDs/-Timeline über alle Fachakten, einheitliche Beweismittel, Wiederholungshinweise, Lockdown mit Ablaufzeit/Freigabe und Übungsmodus.
3. **Community #41–#55 (offen: 8):** native Discord-Events, Discord-Umfragen, zitierter Regelwerk-Assistent, IC/OOC-Datentrennung, Meetings, Lesebestätigungen, Social-Filter und Selbstservice-Aktionen (#55).
4. **Dashboard/Team/Recruiting/Academy #56–#115:** Live-Feed und Suche, volle Widgetanordnung, 360°-Akte, Kompetenz-/Entwicklungsprozesse, Schichtabdeckung, Recruiting-Prüferpipeline, Lernpfade und versioniertes Wiki.
5. **Integration/Intelligence/Workflow/Betrieb #116–#177:** gemeinsame Event-/Policy-/Auditverträge, sichere Prognosen, Workflow-Abhängigkeiten, zentrale Betriebskonsole, vollständige Restore-/Release-/Datenschutzübersicht und BOCHUM-RP-Leitstelle.

Jedes Paket erhält eine eigene Feature-Branch/PR, gezielte Regressionstests, Rechte-/Guild-Isolation, Datenschutz-/Backupprüfung und CI. Eine Funktion wird erst nach Nachweis als „Fertig“ markiert.
## Hinweise für die Weiterarbeit

- Arbeitsverzeichnis ist ein eigener Git-Worktree; der Haupt-Checkout enthält nicht eingecheckte Nutzeränderungen und bleibt unberührt.
- `docs/ROUTEN.md`, `docs/routen_snapshot.json` und `docs/DATENLANDKARTE.md` werden mit `python tools/route_map.py` und
  `python tools/data_map.py` erzeugt. Sie waren auf `main` veraltet; der große Diff in Block 1 stammt daher.
- Lokale Tests unter Windows: Backup-/Restore-Tests scheitern an Dateisperren (WinError 32) und die Browser-E2E-Tests am
  lokalen Setup – auch auf unverändertem `main`. Maßgeblich ist die CI (Linux).
- `pulse_ultimate.py` und `webserver.py` stehen nicht in der Ruff-Liste (`ruff.toml`); neue Module dort eintragen.

## Abschlussprüfung #95 – Browser-Tests (2026-11-14, PR #248)

Neue Playwright-Browsertests für `/applications/board` in `tests/test_e2e_dashboard.py` (27 Tests, vier Klassen `RecruitingBoard*E2ETests`): Desktop/Tablet/Mobil ohne Seitenüberlauf und mit internem Scrollbereich, Suche und Filter, echte Formularaktionen mit Rückkehr zum Board, Rechte (Teammitglied und Recruiting-Rolle, direkte POSTs ohne Schreibzugriff), Tastaturbedienung, Leer-/Fehlerzustand, Datenschutz (keine Antworten/fremden Bewertungen). Datenbasis: `tools/preview_server.py --seed-applications` (synthetisch, Fake-Login, Rolle `recruiter` neu) plus `/__preview/`-Hooks nur mit `--e2e-hooks`.
Gefunden und behoben: fehlende Überschriftenstruktur des Boards (`pulse_phase7.py`). Keine Änderung an den Entscheidungsabläufen. #95 bleibt **Fertig** (alle Kriterien bestanden).

## Block #99 – Interview-Kalender (Branch `feature/recruiting-interview-calendar-99`)

Interviews sind echte Objekte im bestehenden Team-Kalender `/calendar` (`pulse_db.calendar_events`, Kategorie `interview`). Es gibt keine zweite Kalender- oder Recruiting-Verwaltung und keine neue Tabelle; `/suite/calendar` und `/ultimate/calendar` (eigene Datenbestände) bleiben unberührt.

- **Daten:** `applications.json` bekommt optionale Felder: `interview_end`, `interview_lead_id/_name`, `interview_state` (`scheduled`/`cancelled`), `interview_revision`, `interview_heads_up`, `interview_delivery` sowie bei Absage `interview_cancel*`. Alte Datensätze und Kalendereinträge funktionieren unverändert. Der Kalendereintrag trägt keinen Bewerbernamen und keine Bewerbungs-ID; die Rückverknüpfung ist `interview_event_id`. Teilnehmer werden abgeleitet (Bewerber, Prüfer aus `assignments`, Führungskraft, Terminverantwortlicher). Backup/Restore: beide Speicher waren bereits enthalten (`applications.json`, `calendar_events`); `tests/test_interview_calendar.py::BackupRestoreTests` prüft den Roundtrip (läuft nur unter Linux/CI, siehe Windows-Hinweis oben).
- **Ablauf:** `pulse_interviews.schedule/cancel` unter einem Lock: neuer Kalendereintrag → Bewerbung speichern (bei Fehler Rollback und Löschen des neuen Eintrags) → alter Eintrag löschen. `reconcile()` (in `send_interview_reminders`) entfernt Einträge entschiedener Bewerbungen und verwaiste `interview`-Einträge.
- **Rechte:** Termin planen/absagen nur mit `can_manage_applications`, `can_promote` oder Admin; Bewerbungsnummer/Name/Teilnehmerliste/Link im Kalender nur für dieselben Rechte, alle anderen sehen Zeit, Dauer, Status, Teilnehmerzahl (Altbestand mit Namen im Titel wird beim Rendern bereinigt). Fremde Guild und manipulierte IDs werden abgewiesen, Event-IDs kommen nie vom Client.
- **Erinnerungen:** vorhandene Schleife (`send_interview_reminders`), je Termin einmal Team-Hinweis (24 h) und einmal Erinnerung (1 h); vor dem Senden reserviert, Zustellergebnis in `interview_delivery`, kein Retry. #101 bleibt ein eigener Block.
- **Tests:** `tests/test_interview_calendar.py` (54 Tests: Zeit/DST, Teilnehmer, Konflikte inkl. Nebenläufigkeit, Verschieben/Absagen/Fehlerpfade, Erinnerungen, Kalenderprivatsphäre, Routen, Rechte), Browser-E2E `InterviewCalendarAdminE2ETests`, `…RecruiterE2ETests`, `…TeamE2ETests` (`tools/preview_server.py --seed-interviews`).
- **Fortsetzung:** Erinnerungen für alle übrigen Recruitingfälle (#101), Kommunikationsjournal (#100) und Statistik (#102) bauen auf `interview_delivery`/`interview_state` auf.


## Nachtrag 2026-12-14 – Issue #4 Autovervollständigung

- Alle dynamischen Ticket-, Fall-, Aufgaben-, Vorlagen- und Kategorieparameter der geprüften relevanten Slash-Commands sind mit Autocomplete verbunden.
- Teammitglied-Parameter verwenden native `discord.Member`-Optionen von Discord; sie benötigen kein zusätzliches benutzerdefiniertes Autocomplete.
- Der neue Verdrahtungstest prüft die dynamischen Felder und die nativen Mitgliederauswahlen. Bestehende Rechte-, Guild- und Verhaltenstests bleiben aktiv.
- `docs/PULSE_FEATURE_AUDIT_177.md` zählt diesen Arbeitsbranch mit **173 fertig / 4 teilweise / 0 offen**. Die Main-Baseline bleibt bis zum Merge bei 172 / 5 / 0.


## Nachtrag 2026-12-14 – gezielte Live-DOM-Updates

- `pulse_live_refresh.py` lädt bei einem Event die aktuelle Shell-Antwort nach und ersetzt nur eindeutige `data-pulse-live-region`-Bereiche, wenn die Markierungen beider Dokumente übereinstimmen.
- `/me`: Kennzahlen, Wochenübersicht, eigene Tickets, Status und Inbox.
- Zentrales Dashboard: Kennzahlen, Dienststatus, Inbox und letzte Aktivitäten.
- Formulare werden nicht automatisch ersetzt, wenn Eingaben geändert wurden. Ein Seitenwechsel während der Anfrage verwirft die Antwort. Nicht markierte Seitenbereiche behalten den bisherigen geschützten Reload-Fallback.
- Die Features #70/#117 bleiben bis zur Ausweitung auf alle relevanten Dashboard-Bereiche auf **Teilweise**.


## Nachtrag 2026-12-14 – statische Modal-Texte lokalisieren

- `install_response_translation()` übersetzt jetzt zusätzlich bekannte statische Modal-Titel, TextInput-Beschriftungen und Platzhalter, sobald das Modal über `InteractionResponse.send_modal()` gesendet wird.
- Die Übersetzung verwendet nur exakte Einträge aus `COMMON_EN`; unbekannte oder administrativ konfigurierte Texte und freie Nutzereingaben bleiben unverändert.
- Tests decken englische und deutsche Nutzerpräferenzen sowie die unveränderte Behandlung freier Texte ab.
- #10 bleibt teilweise: weitere Antworten, Buttons und Dashboard-Texte müssen noch über den Locale-Katalog laufen.


## Nachtrag 2026-12-15 – Issue #123: zentrale Vorlagenbibliothek vollständig angebunden

- `/vorlagen` verwaltet zusätzlich Moderationsgründe (`warn`, `timeout`, `kick`, `ban`) sowie `welcome` und `leave` mit getrennten Bereichen `title`/`message`.
- Moderationsauswahl kombiniert vorhandene MRT-Legacy-Einträge mit zentralen TPL-Versionen. Alte MRT-IDs und gespeicherte Fallakten bleiben unverändert; die bestehenden Discord-Rechteprüfungen bleiben maßgeblich.
- Die Welcome/Leave-Adminseite synchronisiert beim Speichern neue zentrale Versionen. Join-/Leave-Events verwenden den aktiven zentralen Text; bei Bibliotheksfehlern greift der Legacy-Fallback. Manuell archivierte Bibliothekseinträge werden nicht aus alten Settings reaktiviert.
- `/teamannounce` hat eine optionale, versionsgebundene zentrale Vorlagenauswahl; Freitext, Vorschau, Bestätigung und Veröffentlichung bleiben im bestehenden Ablauf.
- Import, Version, Archiv, Rechte, Guild-Grenzen, Legacy-ID-Erhalt und Fallbacks sind durch Regressionstests abgedeckt. Keine Legacy-Datenbank oder Produktionsdaten wurden migriert oder gelöscht.
