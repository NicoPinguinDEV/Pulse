# Pulse TeamOS – Änderungsprotokoll

> **Release-Übersicht:** Veröffentlichte Versionen und automatisch kategorisierte Release Notes findest du unter [GitHub Releases](https://github.com/NicoPinguinDEV/Pulse/releases). Der Workflow **Pulse Release** erstellt nach erfolgreicher Main-CI einen überprüfbaren Draft mit automatisch generierten Notizen aus den Labels der gemergten Pull Requests. Dieser Eintrag ersetzt nicht das nachfolgende, ausführliche technische Änderungsprotokoll.

## Schichtverwaltung

- Leitungsebene und Führungsebene können Schichten von Teammitgliedern mit niedrigerem Teamrang beenden. Pulse prüft den höchsten konfigurierten Teamrang beider Personen.
- Die laufende Schichtzeit zeigt Sekunden. Mehrere Arbeitsabschnitte werden vor dem Abrunden addiert, damit bei Pausen keine Sekundenbruchteile verloren gehen.

## Dashboard-Aktualisierung und Melonly (24.12.2026)

- Dashboard-Entwürfe bleiben erhalten, wenn während einer laufenden Live-Aktualisierung mit dem Tippen begonnen wird.
- Die Melonly-Spielerakte öffnet sich auch bei einem Ausfall der Roblox-Profilabfrage, wenn der ausgewählte Suchvorschlag bereits eine gültige Spieler-ID enthält.

## Dashboard-Navigation (24.12.2026)

- Der Bereich „Erweiterte Funktionen“ ist aus der Team-Seitenleiste und der Schnell-Suche entfernt. Die zugehörigen Seiten und Funktionen bleiben im Code und behalten ihre bestehenden Routen und Berechtigungsprüfungen.
- Die Einführung verweist nicht mehr auf den ausgeblendeten Bereich. Die Team-/Verwaltungsumschaltung und die übrigen Hauptbereiche bleiben bestehen.

## Befehls-Hilfe: Rechte verschachtelter Slash-Commands (21.11.2026)

- Die Befehls-Hilfe wertet Rechte anhand des tatsächlichen Unterbefehls aus, statt bei gewöhnlichen Gruppen-Unterbefehlen versehentlich den Gruppennamen als Rechteschlüssel zu verwenden.
- Die thematische Einordnung bleibt an der übergeordneten Gruppe orientiert; Alias-Befehle behalten ihre bisherigen ursprünglichen Rechte und Kategorien.
- Regressionstest für einen eingeschränkten Unterbefehl innerhalb einer Gruppe ergänzt.



## Manuelle Teameinstellung: automatische Team- und Ebenenrollen (21.11.2026)

- Bei einer manuellen Einstellung vergibt Pulse weiterhin genau die ausgewählte konfigurierte Rangrolle und ergänzt automatisch die allgemeine Teamler-Rolle, die passende Positions-Ebene sowie die zugehörige Gruppenrolle.
- Positions-Ebenen: Supporter, Moderation, Admin, Eventleitung, Fraktionsverwaltung, Ausbilder, Teamleitung, Management, Serverleitung, Projektleitung, Owner-Team und Rechte Hand.
- Gruppenrollen: Low-Team (Supporter bis Admin), High-Team (Eventleitung bis Management), Leitungsebene (Serverleitung bis Projektleitung) und Führungsebene (Owner bis Founder).
- Alle Zusatzrollen werden vor der ersten Discord-Änderung auf Existenz, Verwaltbarkeit, Bot-Rollenhierarchie und Administratorrechte geprüft. Bei einem fehlgeschlagenen Discord-Schreibvorgang versucht Pulse, teilweise gesetzte neue Rollen zurückzunehmen.
- Rangrollen und bestehende Berechtigungsgruppen bleiben unverändert; Zusatzrollen werden nicht in `team_role_ids` aufgenommen. Keine Datenmigration und keine Änderung bestehender Teammitglieder.

## Backup-Restore: Ressourcenlimits und Race-Condition-Härtung (21.11.2026)

- ZIP-Prüfung begrenzt die Anzahl der Einträge (25.000), die entpackte Gesamtgröße (4 GiB) und die Manifestgröße (32 MiB); Ordner-Einträge und verschlüsselte ZIP-Einträge werden fail-closed abgewiesen.
- Doppelte ZIP-Namen werden jetzt linear gezählt statt durch wiederholte Listen-Suchen geprüft.
- Verifikation und Extraktion eines Restores verwenden denselben geöffneten ZIP-Handle. Ein zwischenzeitlicher Austausch des Dateipfads kann dadurch nicht unbemerkt ein anderes Archiv einschleusen.
- Beim Staging werden Größe und SHA-256 jeder Datei direkt beim Kopieren erneut geprüft, bevor Live-Dateien geändert werden.
- Vorschau stoppt bei ungültigen oder zu großen Archiven vor der Extraktion. Temporäre Restore-Dateien liegen explizit im Datenvolume statt im kleinen Container-TMP.
- Tests: `tests/test_backup_restore_hardening.py` deckt Größen-/Eintragslimits, Manifestlimit, erneute Hash-Prüfung, Staging-Pfad und Dry-Run-Abbruch ab. Keine Produktionsdaten werden verändert.

## AutoMod: Schimpfwortfilter mit Verwarnungssystem (November 2026)

- **Neue AutoMod-Regel `profanity` („Schimpfwort / Beleidigung“, opt-in):** löscht die Nachricht, warnt per DM (1. und 2. Verwarnung) und vergibt ab dem 3. Verstoß innerhalb des Zählfensters (`strike_window_minutes`, Standard 60 Min.) einen Timeout von genau 60 Minuten – jeder weitere Verstoß erneut 60 Minuten (keine Verdoppelung). Andere Regeln (Spam, Erwähnungen, Links, Wortfilter …) fließen nicht in diesen Zähler ein und behalten ihre Eskalation.
- **Erkennung (`pulse_profanity.py`):** lokale Standardliste (Deutsch, Englisch, diskriminierend, Gaming/Abkürzungen) mit Ganzwort-Abgleich nach Unicode-Normalisierung, Leet-Ersetzung, Wiederholungs-Zusammenfassung, Zero-Width-Entfernung sowie Erkennung von „f.u.c.k“, „f u c k“, „f*ck“. Keine Teilstring-Treffer (`class`, `Spaß`, `Assistent` bleiben unberührt). Keine KI, keine neuen Pakete.
- **Persistenz (`pulse_profanity_strikes.py`):** neue Tabelle `profanity_strikes` (wird beim ersten Zugriff angelegt, bestehende Daten bleiben unberührt): Server, Person, Name, Kategorie, Verwarnungsnummer, Maßnahme, Timeout-Dauer, Ergebnis und Ereignis-ID – nie der Nachrichtentext. `(guild_id, message_id)` ist eindeutig: parallele oder wiederholte Events erzeugen keine doppelte Verwarnung. Der Zähler übersteht Neustarts.
- **Dashboard `/admin/security`:** neuer Abschnitt „Schimpfwortfilter“ (nur Administratoren, neue Route `POST /admin/security/profanity`): aktivieren, Wortlisten je Kategorie, eigene Wörter, Standardwörter deaktivieren, Anzeige von Zeitfenster, Timeout-Dauer und Eskalation. Die Aktivierung ändert weder die globale AutoMod-Aktivierung noch den Betriebsmodus; Test- und Beobachtungsmodus bleiben ohne Sanktionen.
- **Tests:** `tests/test_profanity.py`, `tests/test_profanity_automod.py`.

## Re-Audit 177 und ergänzte Funktionslücken (16.11.2026)

- **Live-Synchronisierung (#70/#117):** Der gemeinsame Dashboard-Shell-Hook bindet den Event-Stream an allen internen Shell-Seiten ein. Ein 15-Sekunden-Cursor-Polling dient als Rückfall, wenn SSE nicht verfügbar ist oder wiederholt ausfällt. Nach einem Ereignis werden unveränderte Ansichten automatisch neu geladen; geänderte Formulare werden geschützt und erhalten einen bewussten Refresh-Hinweis. Die Scrollposition bleibt beim automatischen Refresh erhalten.
- **Bewerber-Kommunikation (#123):** Bewerber-DMs, Gesprächserinnerungen und Entscheidungsnachrichten verwenden aktive zentrale Bibliotheksversionen; das Kommunikationsjournal speichert die konkrete Vorlagenversion. Der bestehende Editor synchronisiert weiterhin Legacy-Versionen in die Bibliothek und behält einen sicheren Rückfall bei.
- **Leistungsübersicht (#94):** Die 30-Tage-Bewertung zählt jetzt unterschiedliche erfolgreich absolvierte Trainings je Teammitglied. Wiederholte Versuche am selben Training zählen nicht mehrfach; nicht lesbare Trainingsdaten werden nicht als null gewertet.
- **Tests:** `tests/test_live_refresh.py` prüft globale Shell-Einbindung, Rechte-Domänen, SSE/Polling-Rückfall und manuelles Refresh. `tests/test_teamakte_pages.py` prüft Trainingszählung, Zeitfenster, doppelte Versuche und fehlende Daten.
- **Re-Audit:** 172 Funktionen fertig, 5 teilweise (#4, #10, #70, #117, #123), 0 offen. Die fünf Restpunkte sind in `docs/PULSE_FEATURE_AUDIT_177.md` ausdrücklich benannt; der frühere pauschale 177/177-Status war zu optimistisch.

## Barrierefreiheit und Mobilgeräte (November 2026)

- **Fehler behoben:** `/admin/console` hatte einen JavaScript-Syntaxfehler (zwei falsch maskierte Zeilenumbrüche in einem Python-String); Live-Protokoll und Befehlsausgabe konnten nie laden.
- **Heller Modus (#66):** Sekundärtext, Breadcrumbs, Warnfarben und Status-Pills erreichen jetzt WCAG-AA-Kontrast; weißer Text auf weißen Pills im Hero ist behoben.
- **Mobil (#64):** größere Touch-Ziele für Kartenlinks, Breadcrumbs, Auswahlfelder und Datei-Eingaben bei grobem Zeiger.
- **Werkzeug und Tests:** `tools/ui_crawl.py` prüft alle parameterlosen Seiten (mobil/Desktop, dunkel/hell); `AccessibilityE2ETests` sichert 18 Hauptseiten gegen Skriptfehler, Seitenüberlauf und zu niedrigen Kontrast ab.

## Leitstelle, Academy und Wissen (November 2026)

- **Leitstelle `/leitstelle` (#173, #174, #177, nur Führung, lesend):** im Dienst, Besetzung gegen das Übliche, Support-Warteschlange, Aufgaben, Eskalationen, Auslastung, Termine und Abteilungs-Kennzahlen auf einer Seite.
- **Academy `/academy` (#106, #176):** Lernfortschritt je Lernpfad, Zertifikate mit Auffrischungsstatus, Pflichtlektüre; Führung sieht die Team-Tabelle.
- **Wiki (#111, #113):** Volltextsuche `/wissen`; Pflichtlektüre mit Bestätigung je Version, Meldung ans Team und Abdeckungsansicht. Neue Tabellen `wiki_required_reads` und `wiki_read_acks` (im Backup).
- **Vorgänge (#175):** Abschlussbericht schließt den Fall in einem Schritt; interne Notizen nur für die Leitung. Neue Tabelle `case_closing_reports` (im Backup).
- Tests: `test_leitstelle`, `test_academy`, `test_wiki_plus`, `test_case_report` und Browser-Tests `ControlRoomAndAcademyE2ETests`.

## Abmeldungen: automatische Bereinigung bei Offboarding und Serveraustritt (November 2026)

- **Team-Kick / Verlust der letzten Teamrolle:** Nach einem tatsächlich erfolgreichen Team-Kick (Dashboard, Discord-Zweitfreigabe, automatischer Warn-Team-Kick) oder dem Verlust der letzten konfigurierten Teamrolle werden aktive und zukünftige Abmeldungen beendet: Eintrag gelöscht, Abmeldungsrolle entfernt, Nickname-Suffix mit der bestehenden Schutzlogik zurückgesetzt, Abmeldungs- und Teamliste aktualisiert. Ein fehlgeschlagener Team-Kick lässt die Abmeldung unverändert.
- **Serveraustritt, Kick, Ban:** Die Abmeldung wird gelöscht und die Abmeldungsliste aktualisiert; es werden keine Rollen- oder Nickname-Änderungen am nicht mehr vorhandenen Mitglied versucht.
- Zentral und idempotent in `AbmeldungCog.cleanup_member_absence`; nur Datensätze der betroffenen Guild (alte Einträge ohne Guild-ID nur, wenn das Mitglied in keiner anderen Pulse-Guild ist). Keine Schemaänderung, Abmeldungsgründe werden nicht protokolliert. Technische Beschreibung: `docs/ABMELDUNG_AUTO_BEREINIGUNG.md`.
## Bewerbungen: Journal, Statistik, Vorlagen, Erinnerungen (November 2026)

- **Kommunikationsjournal (#100):** Jede Nachricht an Bewerber (auch fehlgeschlagene) wird in einem verketteten Journal protokolliert (`pulse_app_journal.py`, Tabelle `application_comm_journal`, im Backup enthalten). Ansicht `/applications/journal/{id}` nur für Prüfer; Export und Retention-Bereinigung angebunden.
- **Recruiting-Statistik (#102):** `/applications/statistik` mit Trichter, Conversion, Wartezeiten (mit Stichprobengröße) und Prüfer-Auslastung.
- **Vorlagen (#103):** Bewerber-Nachrichten sind versioniert und wiederherstellbar (Admin).
- **Erinnerungen (#101):** Tägliche Dashboard-Erinnerung an zugewiesene Prüfer bei überfälligen Bewerbungen (3 Tage ohne Prüfung, 7 Tage nach Gespräch ohne Entscheidung); keine Discord-Nachricht, kein Retry.
- Tests: `tests/test_app_journal.py`, `tests/test_recruiting_stats.py`, `tests/test_app_comms_versions.py`.

## Bewerbungen: Interview-Kalender (November 2026)

- **Interview-Kalender (#99):** Gesprächstermine sind echte Einträge im Team-Kalender `/calendar` (Kategorie „Bewerbungsgespräch“, eigene Kennzeichnung, Zeit, Dauer, Status, Teilnehmer, Link zur Bewerbung für Recruiting-Berechtigte) und im Kalender als Monats-Agenda mit Leerzustand. Termine lassen sich mit Dauer und verantwortlicher Führungskraft anlegen, verschieben und absagen (`/applications`); der alte Kalendereintrag wird ersetzt, keine verwaisten oder doppelten Einträge.
- Konflikte: serverseitige Prüfung auf gleichen Bewerber, Prüfer (#96) und Führungskraft; unlesbare Termine blockieren statt zu passieren; veraltete Formulare werden abgewiesen.
- Zeit: Europe/Berlin mit Sommer-/Winterzeit; Zeiten in der Zeitumstellung (fehlende oder doppelte Stunde) werden abgelehnt; Speicherung in UTC.
- Erinnerungen: Bewerber-DM bei Termin, Verschiebung und Absage (neue bearbeitbare Vorlagen), Team-Hinweis 24 h und Erinnerung 1 h vorher, je einmal, ohne Wiederholversuche; Zustellfehler sind sichtbar. Persönliche Benachrichtigungseinstellungen gelten.
- Datenschutz: Normale Teammitglieder sehen im Kalender keine Bewerberdaten (auch alte Einträge mit Namen im Titel werden bereinigt). Alle Änderungen werden auditiert.
- Daten: nur optionale Felder in `applications.json` (`interview_end`, `interview_lead_id`, `interview_state`, `interview_revision`, `interview_delivery` …); keine neue Tabelle, keine Migration.
- Tests: `tests/test_interview_calendar.py` und Browser-Tests (Desktop/Mobil/Rechte) in `tests/test_e2e_dashboard.py`; `tools/audit_counts.py` zählt die Audit-Zeilen automatisch.
## Pulse Intelligenz – lokale Hinweise und Entwürfe (November 2026)

- **`/team/intelligenz` (nur Führung):** regelbasierte Hinweise mit Begründung und Schwelle (#129, #137, #139), Tages- und Wochenberichts-Entwurf (#130, #131), Schichtübergabe-Entwurf (#136) und Führungs-Assistent für feste Fragen (#132).
- Ohne externe KI, nur lesend: Entwürfe werden nicht verschickt, der nächste Schritt ist ein Link, es wird nichts ausgeführt.
- Tests: `tests/test_intel.py`, `tests/test_teamakte_pages.py`.

## Teamakte und Teamplanung (November 2026)

- **360°-Teamakte (#71, #73, #74):** Auf `/member/{id}` fasst ein neuer Block Dienst, Tickets, Bewertung, Schulungen, Auslastung, Warnungen (nur mit Recht), Dienstzeit-Hinweise und Abmeldung zusammen. Sichtbar für Führung und die Person selbst.
- **Entwicklung und Beförderungspaket (#75, #76):** Entwicklungsziele je Person (Tabelle `team_dev_goals`, im Backup); Beförderungspaket mit Kriterien, Trend, Zielen und Datenlücken – nur Entscheidungsgrundlage, der Antrag bleibt im 4-Augen-Ablauf.
- **Teamplanung `/team/planung` (nur Führung):** Auslastung (#81), Verfügbarkeitsmatrix (#92), Dienstzeit-Anomalien mit Regelbegründung (#89), Leistungsübersicht mit offengelegter Gewichtung (#94), Abwesenheitskalender (#87), Wochen-/Monatsbericht mit Kennzahl-Definitionen (#88, nur auf Abruf).
- Tests: `tests/test_teamakte.py`, `tests/test_teamakte_pages.py`.
## Dashboard: Live-Status, Tastatur, Hilfe, Suche (November 2026)

- **Live-Status und Aktivitätsfeed (#58, #70):** Neues Home-Widget „Live-Status“ (Polling alle 15 s, nur bei sichtbarem Tab). Der Feed für die Führung zeigt Handelnde und Aktion aus dem Audit, gefiltert nach Rechten, ohne Detailtexte.
- **Tastaturbedienung (#67):** `?` öffnet die Kürzel-Hilfe, `g` + Buchstabe navigiert; Kürzel gelten nicht in Eingabefeldern.
- **Kontexthilfe (#68):** `pulse_help.tip()` an Widget-Auswahl, Beförderungs-Kriterien, Mindestbesetzung und Schicht-Erinnerung.
- **Globale Suche (#62):** zusätzlich Wissensdatenbank, frühere Artikelversionen und altes Audit (Versionen/Audit nur Führung).
- Tests: `tests/test_dashboard_live.py` und `LiveAndKeyboardE2ETests` (Browser, Desktop und Mobil).
## Zentrale Integration: Vorlagenbibliothek im Aufrufpfad (November 2026, Block F8)

- **Ticket-Schnellantworten (#123):** `/antwort` und sein Autocomplete lesen aus der Vorlagenbibliothek (`pulse_ticket_replies.py`), mit dem alten Speicher als Übergangs-Fallback. Gleiche Rechte wie zuvor, je Server getrennt, archivierte Vorlagen werden weder angeboten noch aus dem alten Speicher wiederbelebt, eingesetzte Werte und Texte werden gegen Massen-Erwähnungen geschützt, die verwendete Version wird als Ereignis `ticket.quick_reply_sent` im Ticketverlauf festgehalten. Alte Antworten werden weiter wörtlich gesendet.
- Keine zweite Verwaltung: Die Seite „Ticket-Werkzeuge“ bleibt die Oberfläche; jedes Speichern wird als neue Version in die Bibliothek gespiegelt (ein Bibliotheksfehler blockiert das Speichern nicht). Keine automatische Datenmigration.
- Bewerber-Nachrichten, Ankündigungen, Moderationsgründe und Willkommenstexte sind nicht angebunden; Begründung und Vorgehen in `docs/PULSE_F8_PHASENBERICHT.md`. #123 bleibt „Teilweise“.

## Zentrale Integration: Ticket-Ereignisse angebunden (November 2026, Block F7)

- Alle zehn Ticket-Ereignisse von Bot (`cogs/tickets.py`: erstellt, geschlossen, eskaliert, Archiv-/Löschfehler) und Dashboard (`webserver.py`: übernommen, wieder geöffnet, Priorität, geschlossen, Archivfehler) tragen jetzt die Korrelations-ID `ticket:<id>`. Der Ereignistyp bleibt unverändert, damit die Startseite, Anti-Nuke- und Testabfragen weiter funktionieren.
- `pulse_events.history(correlation_id="ticket:<id>")` zeigt den ganzen Ticketverlauf aus Bot und Dashboard zusammen und ist mit dem Ticket-Recht lesbar (nicht nur für Administratoren), begrenzt auf Ticket-Ereignisse; andere Rechte und andere Präfixe bleiben verweigert. Neuer Wächtertest stellt sicher, dass kein Ticket-Ereignis ohne diese ID geschrieben wird.

## Zentrale Integration: Vorlagenbibliothek (November 2026, Block F6)

- **`pulse_templates.py` (#123):** Eine verwaltete Bibliothek für Ticket-Schnellantworten, Bewerber-Nachrichten, Ankündigungen und Moderationsgründe. Versioniert (Bearbeiten legt eine neue Version an, alte bleiben lesbar, gleichzeitiges Bearbeiten wird erkannt), archivieren statt löschen, Titel je Art und Bereich eindeutig, Platzhalter je Art beim Speichern geprüft (`{name}`, klein geschrieben, kein Attributzugriff, keine Formatangaben), beim Rendern werden fehlende Werte zu „–“, `@everyone`/`@here`/Rollen-Pings neutralisiert und die Länge begrenzt. Rechte je Art über `pulse_policy` (fail-closed), jede Änderung ist ein Contract-Ereignis.
- Neue Tabellen `message_templates` und `message_template_versions` (Teil des Backups, in der Datenlandkarte). `import_legacy()` kopiert bestehende Bewerber-Texte und Schnellantworten wiederholbar in die Bibliothek, ohne die alten Speicher zu ändern; die bisherigen Module nutzen weiter ihre eigenen Speicher, #123 bleibt „Teilweise“. Moderationsgründe behalten vorerst ihren eigenen versionierten Speicher.

## Zentrale Integration: Aktionskarten und Aufgaben (November 2026, Block F5)

- **`pulse_action_cards.py` (#121):** Eine Bestätigungskarte für sensible Discord-Aktionen statt dreier Varianten. Nur die startende Person kann bestätigen oder abbrechen (andere erhalten eine private Meldung, die Karte bleibt nutzbar), einmalig verwendbar (auch bei Doppelklick), läuft ab, **prüft das Recht beim Bestätigen erneut** (entzogene Rolle stoppt die Aktion), meldet Fehler nur mit Fehler-ID und schreibt jedes Ergebnis als Contract-Ereignis. Entscheidungslogik ohne Discord-Abhängigkeit (`ActionCard`), dünner Button-Adapter (`ActionCardView`).
- **`pulse_task_actions.py` (#124):** Eine Regel für Aufgabenänderungen in Bot und Dashboard. Bisher: Dashboard erlaubte `can_promote`, `/taskdone` nicht; das Dashboard schrieb weder Ereignis noch Benachrichtigung. Jetzt gilt die Dashboard-Regel (Policy `task.manage` = `can_manage_tasks` oder `can_promote`), Zuständige dürfen nur den Status ändern, jede Änderung schreibt dasselbe Ereignis (Korrelation `task:<id>`, erscheint im Live-Strom) und benachrichtigt neue Zuständige bzw. die erstellende Person, nie den Handelnden.
- Bestehende Bestätigungsansichten, die Route `/tasks/update` und `/taskdone` sind noch nicht umgestellt; #121/#124 bleiben „Teilweise“.

## Zentrale Integration: Eventbus (November 2026, Block F4)

- **`pulse_eventbus.py` (#117):** Echtzeit-Abgleich beider Oberflächen auf der dauerhaften `events`-Tabelle (SQLite-`rowid` als Cursor, nichts geht bei Neustart verloren). `poll()` ist der garantierte Fallback, `stream()` ein SSE-Generator, der nach `pulse_events.emit` in etwa 0,25 s weckt und sonst alle 3 s nachsieht, sodass auch die bisherigen `record_event`-Aufrufer ankommen. Reconnect über `Last-Event-ID`/Cursor ohne Doppel und Lücken; ein Cursor hinter dem Tabellenende wird als `reset` gemeldet.
- Sicherheit: je Betrachter gefiltert und fail-closed (Domänenrecht aus `pulse_policy`, bei Fallbezug zusätzlich das Recht der Fallart, alles Unbekannte nur für Administratoren). Nach außen geht nur eine Kurzfassung (IDs, Zeit, Domäne, Link), nie Payload oder Akteurname. Verbindungen sind begrenzt (50 gesamt, 3 je Person, 5 Minuten je Stream).
- Noch an keine Route und keinen Client angebunden (braucht ROUTEN.md-/Snapshot-Anpassung), #117 bleibt „Teilweise“.

## Zentrale Integration: Rechte-Policy (November 2026, Block F3)

- **`pulse_policy.py` (#120):** Benannte Aktionen (z. B. `case.view.BM`, `ticket.manage`) mit den Rechten, die sie freischalten. `can()`/`require()` sind fail-closed (unbekannte Aktion, ungültiges Rechte-Objekt oder ein Wert ungleich `True` verweigern), Administratoren dürfen alles, ihre Rechte werden weiterhin nur in `pulse_permissions` berechnet.
- Parität belegt: für jede Kombination der betroffenen Rechte entscheidet die Policy gleich wie `pulse_case_registry.allowed_kinds` und die bisherigen Inline-Prüfungen (Moderationsfälle, AutoMod). Keine bestehende Prüfung wurde geändert oder erweitert; Routen und Bot-Befehle nutzen die Policy noch nicht, #120 bleibt „Teilweise“.

## Zentrale Integration: Inbox-Contract und Direktlinks (November 2026, Block F2)

- **`pulse_inbox_contract.py` (#118/#119):** `deliver()` sendet ein Ereignis (Domäne/Aktion aus `pulse_events`) an mehrere Personen: Kategorie je Domäne statt Stichwort-Raten, Link über `link_for()`, Dedupe je Fall und Aktion (derselbe Schritt benachrichtigt niemanden doppelt). Ein fehlerhafter Empfänger stoppt die übrigen nicht, ungültige Eingaben senden nichts.
- `link_for()` liefert nur interne Pfade bestehender Seiten (Fallverlauf, Ticket-Transkript), `absolute_link()` baut daraus die Discord-URL und lehnt externe oder protokollrelative Ziele ab. Ein Link vergibt keine Rechte; die Zielseite prüft weiter.
- `pulse_db.notify` und `pulse_notify_prefs.decide` haben ein optionales `category`; alle bisherigen Aufrufe verhalten sich unverändert. Bestehende `notify`-Aufrufer sind noch nicht migriert, #118/#119 bleiben „Teilweise“.

## Zentrale Integration: Ereignisvertrag (November 2026, Block F1)

- **`pulse_events.py` (#116/#122/#125, Fundament):** Einheitlicher Vertrag für Ereignisse auf der bestehenden `events`-Tabelle. `emit()` schreibt `<domain>.<aktion>` mit festem Payload (`schema`, `domain`, `action`, optional `case_ref`/`correlation_id`) und prüft die Eingabe; `describe()` liest neue und alte Zeilen einheitlich; `history()` liefert die Ereignisse eines Falls und prüft dieselben Rechte wie die jeweilige Fallart (fail-closed, Korrelations-ID ohne Fallreferenz nur für Administratoren).
- Keine Schema-, Daten- oder Aufruferänderung: `pulse_db.record_event` und die 33 bestehenden Aufrufer bleiben unverändert, alte Zeilen werden nur beim Lesen klassifiziert. Die Aufrufer werden in späteren Schritten migriert; #116/#122/#125 bleiben bis dahin „Teilweise“.
## Betriebskonsole (November 2026)

- **`/admin/betrieb` (nur Administratoren, lesend):** Übersicht (Bot, Speicher, Datenträger, Fehlergruppen, langsamste Route, Release), Fehlergruppen (#155), Latenz je Route (#157), Ressourcenverlauf über 14 Tage (#158), Admin-Aktionen aus Audit und Einstellungs-Historie (#165), Aufbewahrungsmatrix (#172) und Rechte-Abgleich Discord/Pulse (#160).
- Neue Tabellen `ops_error_groups` (im Backup) und `ops_resource_samples`; die Latenzmessung läuft in der vorhandenen Middleware, die Ressourcenmessung im vorhandenen Automations-Loop (höchstens alle 5 Minuten).
- Tests: `tests/test_ops.py`, Browser-Tests `OperationsConsole*E2ETests`.

## Bewerbungen: Kanban-Pipeline (November 2026)

- **Bewerbungs-Board (#95):** `/applications/board` bearbeitet Bewerbungen direkt an der Karte: Entscheiden (Einladung, Ablehnen, Einstellen/Ablehnen nach Gespräch) und Prüfer zuweisen über dieselben geprüften Abläufe wie die Bewerbungsseite (Rollen, DM, Audit, Mindestbewertungs-Policy). Karten zeigen Status, Wartezeit/Frist, Prüfer und Bewertungsfortschritt; Suche und Filter (überfällig, mir zugewiesen, ohne Prüfer); Leer-/Fehlerzustände.
- Sicherheit: Statuswerte unverändert, keine Spaltenänderung ohne Entscheidung; veraltete oder doppelte Übermittlungen werden abgewiesen („inzwischen bearbeitet“); Rücksprung nur zum Board; Datensätze fremder Guilds werden nicht angezeigt oder bearbeitet. Keine Datenmigration.
- Browser-Tests (#95): 27 neue Playwright-Tests für das Bewerbungs-Board (Layout Desktop/Mobil, Suche/Filter, Formularaktionen, Rechte, Tastatur, Fehler-/Leerzustände, Datenschutz). Das Board hat jetzt eine Überschriftenstruktur (`h1`/`h2`) für Screenreader.

## Bewerbungen: Prüferzuweisung und unabhängige Bewertung (November 2026)

- **Zuweisung (#96):** Die Leitung weist Bewerbungen bis zu 5 Prüfern zu; die Seite zeigt die Last je Prüfer und schlägt die am wenigsten belasteten vor.
- **Unabhängige Prüfer (#97):** Bewertungen anderer sind erst nach der eigenen sichtbar (Leitung sieht alle). Optionale Empfehlung je Prüfer. Administratoren können eine Mindestzahl unabhängiger Bewertungen vor einer Entscheidung vorgeben (Standard 0 = aus).
- Bewerbungsdaten bleiben in `applications.json`; neue Felder (`assignments`, `recommendation`) sind optional, alte Datensätze funktionieren unverändert.

## Ticketlast-Prognose (November 2026)

- **#127:** `/suite/forecast` zeigt je Tag die erwartete Ticketzahl mit 80 %-Bereich, Verlässlichkeit, Datenbasis und Trend. Ohne ausreichende Daten werden keine Zahlen erfunden. Keine neue Tabelle.
## Zertifikate und Auffrischung (November 2026)

- **Automatische Zertifikate (#109):** Wer eine Schulung besteht, erhält ein Zertifikat mit Prüfcode (`/training`, `/training/certificate/{code}`; nur Inhaber und Schulungsleitung).
- **Auffrischungsschulungen (#110):** Pro Schulung lassen sich Gültigkeit und Vorwarnzeit festlegen; Inhaber werden einmal vor und einmal nach Ablauf benachrichtigt, Leitung sieht fällige Zertifikate. Standard ohne Regel: unbegrenzt gültig.
- Neue Tabellen sind im JSON-Backup enthalten; manuell vergebene Zertifikate (`ultimate_certificates`) bleiben unverändert.
## Schicht-Erinnerungen (November 2026)

- **#86:** Eingeplante Personen werden einstellbar lange vor Schichtbeginn erinnert (Standard 30 Min., `/suite/schedule`). Je Schicht und Startzeit genau eine Benachrichtigung; verschobene Schichten erinnern erneut. Nur Abfrage der heutigen und der folgenden Tage, keine neue Tabelle.
## Dienstplan und Dienstabdeckung (November 2026)

- **Dienstplanung (#83):** Eingaben werden geprüft, überlappende Dienste derselben Person abgelehnt, Dienste lassen sich absagen (mit Benachrichtigung und Audit).
- **Dienstabdeckung (#85):** Mindestbesetzungsregeln je Wochentag und Zeitfenster; `/suite/schedule` zeigt Lücken der nächsten 7 Tage. Neue Tabelle `suite_schedule_minimums` (nur Hinweis, keine automatische Zuweisung).
## Lockdown-Ablauf, Zweitfreigabe und Sicherheitsübungen (November 2026)

- **Lockdown (#20):** Dauer (optional, auch als Standard) mit automatischem Aufheben; optionale Freigabe des manuellen Starts durch eine zweite Administratorin/einen zweiten Administrator. Ohne Einstellung bleibt alles wie bisher; der automatische Anti-Nuke-Lockdown wird nie verzögert. Neuer Job `Anti-Nuke Lockdown-Ablauf (1 min)`.
- **Sicherheitsübungen (#21):** `/admin/security#drills` – Probeläufe für Raid, AutoMod und Lockdown ohne Wirkung; Berichte in der neuen Tabelle `security_drills` (im Backup).
## Fall-Beweise und Wiederholungshinweis (November 2026)

- **Beweisverwaltung (#14):** Zu jeder Fallreferenz gibt es eine Beweisliste (`/mod-cases/beweise`, `/mod beweise`, `/mod beweis-hinzufuegen`). Links und Notizen mit Quelle, Altbestände werden mitgezeigt, Entfernen nur mit Grund und nachvollziehbar. Neue Tabelle `case_evidence` (im Backup).
- **Wiederholungshinweis (#16):** `/mod fall`, `/mod verlauf`, die Bestätigung nach einer Maßnahme und der Gesamtverlauf zeigen, wie viele Fälle einer Person in 90 Tagen über alle sichtbaren Fallarten zählen – mit Begründung der Stufe. Nur ein Hinweis, keine automatische Maßnahme.

## Fall-Gesamtverlauf (November 2026)

- **Gesamtverlauf (#12):** Unter Bürger-Moderation → „Gesamtverlauf“ (`/mod-cases/verlauf`) und mit `/mod verlauf` sehen berechtigte Personen alle Fallereignisse einer Person über Bürger-Moderation, Team-/Spielerfälle, Teamwarnungen und KI-Moderation chronologisch. Jede Akte erscheint nur mit dem Recht, das ihre eigene Ansicht schon verlangt. Eine nicht lesbare Akte wird angezeigt, statt den Verlauf zu verfälschen.
- **Fallreferenzen (#11, teilweise):** Jeder Fall ist über eine eindeutige Referenz wie `BM:MOD-1A2B3C`, `TF:PX-2026-0001`, `TW:warn_…` oder `KI:…` auffindbar (`/mod fall`). Bestehende Fallnummern bleiben unverändert; einen gemeinsamen Nummernkreis gibt es noch nicht.
- Rein lesend, keine neue Tabelle, keine Datenmigration. Einsichten werden protokolliert.

## Spieler-Selbstservice (November 2026)

- **Event-Rückmeldung über Discord (#55):** Mit `/event-rueckmeldung` sagen Teammitglieder privat zu einem kommenden Team-Termin zu oder ab oder ziehen ihre Rückmeldung zurück. Termine werden per Autovervollständigung vorgeschlagen. Es gelten dieselben Regeln wie im Dashboard-Kalender, weil beide jetzt dieselbe Funktion verwenden. Zusätzlich ist der Zugang zum Dashboard nötig, und es sind nur Termine wählbar, die noch nicht begonnen haben. Jede Änderung landet im Audit-Log.
- **`/selbstservice`:** zeigt eigene offene Tickets, kommende Rückmeldungen und Benachrichtigungseinstellungen privat in einer Ansicht. Fällt ein Teil aus, werden die anderen trotzdem angezeigt.
- Keine neue Tabelle, keine Migration, keine Rechteänderung.

## Datenschutzanfragen (November 2026)

- **Anfragen-Workflow (#171):** Administratoren verwalten unter Verwaltung → Datenschutz → Anfragen Auskunft, Berichtigung, Löschung, Einschränkung und Widerspruch mit Frist (1 Monat, einmal verlängerbar), Status, Zuständigkeit, internen Notizen und vollständigem Verlauf. Eine lesende Datenbestandsprüfung zeigt, wo Daten zu einer Discord-ID liegen; der JSON-Export bleibt die Auskunft.
- **Discord:** Spieler stellen mit `/datenschutz-anfrage` privat eine Anfrage für sich selbst und sehen mit `/datenschutz-status` den Stand. Administratoren werden in der Pulse-Inbox informiert, überfällige Anfragen erinnern täglich.
- Pulse ändert oder löscht dabei keine Daten automatisch. Neue Tabellen sind im Backup und im Personenexport enthalten.
## Moderationsstatistik (November 2026)

- **Auswertung (#24):** Neue Seite „Moderationsstatistik“ (`/mod-cases/stats`) für Personen mit Moderationsrecht: /mod-Fälle der letzten 7, 30 oder 90 Tage nach Maßnahme und Ergebnis, mittlere Dauer bis zum Abschluss, Anteil zugestellter DMs, Fälle mit Beweis oder Begründungsvorlage, Wiederholungen und Vergleich zum Vorzeitraum. AutoMod-Maßnahmen je Regel mit Fehlalarmquote und Prüfdauer; Testtreffer werden getrennt gezählt. CSV-Export.
- Nur lesend, je Discord-Server getrennt; keine neue Tabelle.

## Tickets: Eskalation überfälliger Tickets und Frist für das Wiederöffnen (November 2026)

- **Eskalation (#28):** Bleibt eine Erinnerung ohne Wirkung – niemand übernimmt das Ticket oder der Bearbeiter antwortet weiter nicht –, informiert Pulse nach der eingestellten Zeit einmal die Ticket-Führungsebene: im Protokollkanal und in der Pulse-Inbox. Das Ticket trägt in der Ticket-Zentrale die Markierung „Eskaliert“. Pulse ändert dabei weder Bearbeiter noch Priorität. Einstellbar unter „Ticket-Automatik“, auch je Kategorie; Standard ist aus.
- **Wiederöffnen (#35):** Administratoren können eine Frist in Tagen festlegen, nach der Ticket-Manager geschlossene Tickets nicht mehr wieder öffnen können (0 = unbegrenzt wie bisher; Administratoren dürfen immer).
- **Fehlerbehebung:** Ein wiedergeöffnetes Ticket galt sofort als überfällig und bekam keine Übernahme-Erinnerung mehr. Wartezeit und Erinnerungen beginnen jetzt mit dem Wiederöffnen neu.
- **Automatische Zuteilung (#26):** Abgemeldete Teammitglieder bekommen keine neuen Tickets mehr automatisch zugewiesen.
- **Auslastung (#40):** Die Ticket-Zentrale zeigt Führungskräften offene Tickets je Bearbeiter und warnt an der Kapazitätsgrenze.

## Gespeicherte Filter für Listen (November 2026)

- **Meine Ansichten (#61):** Auf Tickets, Bewerbungen, Teamakten, Bürger-Moderation und Automationen lässt sich der aktuelle Filter unter einem Namen speichern, mit einem Klick wieder anwenden, ersetzen und löschen. Ansichten sind persönlich (höchstens 12 je Seite) und ändern keine Rechte.
- Teamakten (`/ultimate/team`) lassen sich jetzt nach Name und Status filtern.
- Neue Tabelle `dashboard_saved_views` (im JSON-Backup und im Personenexport enthalten).

## Lokale Zusammenfassungen für Tickets und Bewerbungen (November 2026)

- **Ticket-Übergabe (#36/#134):** `/ticket zusammenfassung` und die neue Dashboard-Seite „Übergabe-Zusammenfassung“ am Ticket nutzen dieselbe lokale Logik: bisheriger Sachstand, offene Fragen, bereits durchgeführte Schritte, beteiligte Personen und nächster sinnvoller Schritt – jeweils mit Quelle. Offene Tickets werden aus dem Kanal gelesen, geschlossene aus dem Transkript. Keine externe KI.
- **Bewerbungen (#135):** Recruiting-Berechtigte sehen je Bewerbung eine strukturierte Übersicht (Umfang, Kernsätze als Zitat, Praxisaufgaben, vorhandenes Testergebnis, Hinweise zur Vollständigkeit). Sie bewertet nicht und empfiehlt nichts.
- **Fehlerbehebung:** In mehreren `/ticket`-Antworten (Verknüpfungen, ähnliche Tickets, Zusammenfassung) erschienen Zeilenumbrüche als Text `\n`.

## Workflow-System: Versionen, Wiederholungen, mehrstufige Freigaben (November 2026)

- **Versionierung (#149):** Jede geänderte Automation wird als unveränderliche Version gespeichert (Datenbank-Trigger verhindern Ändern und Löschen). Unter „Versionen“ gibt es Verlauf, Feldvergleich und Wiederherstellen. Wiederherstellen legt eine neue Version an, prüft die alte Definition mit den heutigen Regeln und Rechten und pausiert die Automation.
- **Wiederholungen (#148):** Pro Automation einstellbar (0–5 Versuche, Wartezeit verdoppelt sich je Versuch, höchstens 6 Stunden). Wiederholt werden nur fehlgeschlagene Aktionen, nie erfolgreiche. Nicht behebbare Fehler, ein unterbrochener Versuch und der Notfall-Lockdown landen in der Dead-Letter-Liste und laufen erst nach manueller Bestätigung erneut. Standard bleibt „aus“.
- **Freigaben (#144/#145):** Bis zu drei Stufen in fester Reihenfolge (Führungskraft oder Administrator, 1–5 Freigaben je Stufe, Frist). Jede Person entscheidet höchstens einmal, niemand gibt den eigenen Lauf frei. Ablehnung (mit Begründung), Fristablauf, geänderte, pausierte oder gelöschte Automation beenden den Antrag. Sicherheits-Automationen geben nur Administratoren frei. Testläufe brauchen keine Freigabe.
- Neue Tabellen `ultimate_automation_versions`, `ultimate_automation_retries`, `ultimate_automation_approvals` in `pulse.db` (im Komplett-Backup enthalten); Warteschlangen und Verlauf sind begrenzt. Verarbeitung im bestehenden 60-Sekunden-Lauf, kein neuer Hintergrundprozess.

## Öffentliche Website (November 2026)

- Neue öffentliche Startseite unter `/` sowie `/regelwerk`, `/faq`, `/fraktionen`, `/news`, `/impressum`, `/datenschutz`, `/cookies` und `/sicherheit`. Die Login-Karte liegt jetzt unter `/team-login`, angemeldete Teammitglieder landen weiter auf ihrer Startseite.
- News veröffentlichen Administratoren unter `/admin/website`. Dort stehen auch die noch fehlenden rechtlichen Angaben.
- Solange Pflichtangaben fehlen, weisen die Seiten darauf hin und die Website bleibt für Suchmaschinen gesperrt. Siehe `docs/RECHTLICHE_FREIGABE.md` und `docs/OEFFENTLICHE_WEBSITE.md`.
- Sicherheit: `/healthz`, `/health` und `/ultimate/status` zeigen Besuchern keine Version, Speicherwerte oder Jobnamen mehr. Caddy sperrt `/healthz` und `/health` nach außen.

## Automatische Bürgerrolle und Entfernung der Verifikation (November 2026)

- Neue menschliche Mitglieder erhalten beim Serverbeitritt automatisch die Bürgerrolle `1531303733311307997`.
- Das bisherige Verify-System wurde entfernt: keine Unverifiziert-Rolle, kein Button, kein Verifikations-Panel und keine Erinnerungs-Pings mehr.
- Die Zuweisung prüft Zielserver, Rollenexistenz, „Rollen verwalten“ und Rollen-Hierarchie. Bestehende Mitglieder werden nicht automatisch verändert.

## Unveröffentlicht – Betrieb auf dem Vionity-VPS

- **Anonymes Schulungsfeedback:** Teammitglieder können nach einer absolvierten Schulung eine Sternebewertung und optionalen Kommentar abgeben; die Auswertung zeigt aggregierte Werte und anonyme Kommentare.

- **Rollen-Lernpfade:** Schulungen lassen sich konfigurierten Teamrollen als geordnete Lernpfade zuweisen; der Fortschritt zählt nur eindeutig bestandene Schulungen.

- **Wiki-Versionierung:** Jede Bearbeitung erhält eine unveränderliche, nummerierte Revision. Eine Wiederherstellung erstellt eine neue Revision, statt ältere Versionen zu überschreiben; Legacy-Artikel erhalten beim ersten Edit einen Ausgangssnapshot.

- **Sicherheit/Betrieb (Phase 13.1 – Production Readiness, Details `docs/PHASE13_1_BERICHT.md`):** Die Datenmigration ist fail-closed (nur mit erreichbarem Docker-Daemon und nachweislich gestopptem Container), kopiert atomar ohne Überschreiben und folgt keinen Symlinks; neuer Rückweg `pulse_migrate_data.py --rollback` (veraltete Kopien werden beiseitegelegt, nie gelöscht). Alle Root-Skripte nutzen dieselbe Deploy-Sperre; scheitert der erste Deploy ins Datenverzeichnis-Layout, wird Pulse gestoppt statt mit veralteten Daten gestartet. Neuer CI-Job testet die echte Docker-Compose-Konfiguration (read-only, `/data`, Healthcheck, Shutdown) ohne Discord.
- **Sicherheit/Betrieb (Phase 13 – Datenisolation, Details `docs/PHASE13_BERICHT.md`):** Code und Laufzeitdaten sind getrennt. Alle Datenpfade laufen über `pulse_paths.py` (`PULSE_DATA_DIR`; ohne Variable unverändert das Arbeitsverzeichnis). Im Container ist der Code schreibgeschützt (`read_only: true`, root-eigen), beschreibbar sind nur `/data` (Host `/opt/pulse/data`) und ein kleines `/tmp`; `.env`, `.git`, `deploy/`, `scripts/`, `systemd/` sind im Container nicht mehr sichtbar (SEC R-05/R-06). Der Commit im Systemstatus kommt aus `PULSE_GIT_SHA` (Build-Information). Neue Migration `scripts/pulse_migrate_data.py` (Probelauf, geprüftes Backup, Prüfsummen, keine Überschreibungen, idempotent). Pulse startet nicht auf einem leeren oder halb migrierten Datenverzeichnis (Exit 78). **Vor dem ersten Deploy ist die manuelle Migration nötig** (`VPS_DEPLOYMENT.md`, Phase 13); bis dahin bricht der Deploy ohne Änderung ab.
- **Behoben (Start/Import/Lifecycle, Phase 9 – Details `docs/PHASE9_BERICHT.md`):** `import main` und `import webserver` hatten Nebenwirkungen: Wechsel des Arbeitsverzeichnisses, Laden der `.env` des Checkouts, Anlegen von `logs/` und Tabellen/Default-Settings in `pulse.db`. Das passiert jetzt nur noch beim echten Start (`python main.py` → `prepare_process()`/`init_runtime()`); Reihenfolge und Produktionsverhalten bleiben gleich. Beim Beenden liefen Automation-Engine samt Watchdog-Thread, der 5-Minuten-Loop der Suite sowie laufende Namenspräfix- und Recovery-Massen-Syncs weiter; sie werden jetzt beendet (Recovery zwischen zwei Nutzern). Ein halb fehlgeschlagener Dashboard-Start schließt geöffnete Ressourcen, der Webserver wird nie doppelt gestartet. Zwölf Testmodule erreichten `./pulse.db` und `.session_secret` im Arbeitsverzeichnis (lokal: echte Daten) – jetzt Temp-Ordner, die CI prüft auch `*.db`, `.session_secret` und `logs/`.
- **Behoben (Komplett-Backup, Phase 8 – Details `docs/PHASE8_PLAN.md`):** Eine Upload- oder Transkriptdatei, die während der Sicherung gelöscht wurde, brach das ganze Backup ab; sie wird jetzt als „nicht lesbar“ im Manifest vermerkt und gemeldet. Abgebrochene Sicherungen hinterlassen keine `*.zip.tmp` mehr (wurden nie bereinigt). Der Probelauf zeigt beschädigte oder fehlende Datenbanken im Backup als Problem an und sperrt die Wiederherstellung, statt mit HTTP 500 abzubrechen. Der Bestätigungsdialog vor der Wiederherstellung erschien nie (`confirm` wurde vom gleichnamigen Formularfeld verdeckt) – behoben.
- **Tests/Werkzeuge:** Tests aus `test_security_hardening.py` schrieben `team_data.json`/`audit_logs.json` ins aktuelle Verzeichnis; Preview-Server und Lasttest legten `backups/` im Checkout an. Beides bleibt jetzt im Temp-Ordner, die CI prüft es. Neuer Rechte-Sweep über alle schreibenden Routen mit Login ohne Rechte; neue E2E-Abläufe für Backup/Probelauf/Restore-Schutz (Desktop, Mobil, Teammitglied).

- **Behoben (Discord-KI-Chat):** Ohne gesetztes `PULSE_SUPPORT_PROVIDER` nutzte der Chat OpenAI, die KI-Moderation dagegen Gemini. Wer nur `GEMINI_API_KEY` eingetragen hatte, bekam deshalb dauerhaft „nicht vollständig konfiguriert“. Beide verwenden jetzt dieselbe Erkennung (`pulse_ai_client.resolve_provider`). Gemini-Thinking-Modelle konnten das Token-Budget aufbrauchen und eine leere Antwort liefern („KI-Dienst nicht erreichbar“). Pulse sendet jetzt `reasoning_effort=low` und meldet `finish_reason=length` verständlich. Ein unbekanntes Modell (HTTP 404) führt nicht mehr zu einem Dauerfehler: Pulse wechselt auf ein Ersatzmodell. Ein einzelnes Minutenlimit (HTTP 429) legte den Chat mindestens 5 Minuten still; jetzt beginnt die Pause bei 30 s bzw. dem `retryDelay` des Anbieters. Ein erschöpftes Kontingent pausiert weiterhin lang.
- **Neu (KI-Chat):** Offline-Antworten aus der Wissensbasis bzw. den Team-Vorlagen, solange keine KI erreichbar ist, klar als Auszug ohne KI gekennzeichnet (`PULSE_SUPPORT_OFFLINE_FALLBACK`). Lange öffentliche Antworten werden auf bis zu drei Nachrichten verteilt statt abgeschnitten. `/ki_vergessen` löscht den eigenen Verlauf, `/supportbot_status` zeigt aktives Modell, letzten Fehler und Zähler. Tests: `tests/test_ai_client.py`, `tests/test_support_assistant_cog.py`.

- **Sicherheit (Security Hardening, Details und Tests: `docs/SECURITY_HARDENING.md`):** Beförderungsanträge vergeben nur noch Teamrollen unterhalb des eigenen Rangs, ohne Selbstfreigabe (vorher war jede Rolle unter der Bot-Rolle vergebbar, auch mit Discord-Admin). KI-Moderations-Buttons verlangen das Recht für genau die Sanktion samt Rollenhierarchie; Team-Warns laufen über denselben Weg wie `/warn`. Einstellung nach Gespräch, Rollenmanager (Rollen mit Serverrechten nur durch Admins) und Warn-Rücknahme (nicht eigene oder ranghöhere) prüfen den Rang. `/pulse-approve` beachtet Emergency Lock und Schutzsperre. Recovery löscht Einwilligungen nur noch bei `invalid_grant`. Weitere Punkte: gefälschte Host-Header in Bot-Links, unwiderrufbare Sitzungen ohne `sid`, Markdown-Injection im Bewerbungs-Alert, SSRF-Sonderadressen, Anhang-Typen, Host-Agent-Body, Container (`cap_drop`, `no-new-privileges`, `pids_limit`), `safe.directory` im Boot-Update, Deploy-Sperre unter systemd, alle Actions per SHA gepinnt.
  **Verhaltensänderungen:** Team-Warns aus der KI-Moderation gelten 7 Tage (Standard des Dashboards); Review-Buttons für Bürger-Sanktionen brauchen `can_moderate_kicks`/`can_moderate_bans` plus das Discord-Recht; ein Login wird mit 503 abgelehnt, wenn die Sitzung nicht gespeichert werden kann.

- **Behoben:** Öffneten zwei Personen `/ultimate/team` gleichzeitig zum ersten Mal nach einem Teambeitritt, antwortete eine Anfrage mit 500 (`UNIQUE constraint failed: ultimate_profiles.user_id`). Das Profil wird jetzt mit `INSERT OR IGNORE` angelegt; ein Test mit zwei Threads bildet das nach.
- **Lasttest:** `tools/load_test.py` kann jetzt parallele Clients (`--concurrency`) und einen Dauerlauf (`--soak-seconds`), meldet p95/p99, Fehlerquote und den cgroup-Speicher. Der neue, nur manuell startbare Workflow „Pulse Lasttest“ führt ihn im Produktionsimage unter dem VPS-Budget aus (768 MiB RAM + 256 MiB Swap, 2 CPUs). Er gehört nicht zum Deploy-Gate.

- **Behoben (Datenverlust bei Parallelzugriff, K-04):** Drei Abläufe luden `team_data.json` bzw. `applications.json`, warteten auf Discord (Rollen entfernen/vergeben, Team-Kick) und speicherten danach die ganze alte Kopie zurück. Was ein anderer Handler in dieser Zeit gespeichert hatte, ging verloren: eine neue Verwarnung, eine Notiz, eine eingegangene Bewerbung oder eine Stimme. Betroffen waren die Bereinigung abgelaufener Warn-Folgerollen (läuft über alle Mitglieder), der Test-Supporter-Team-Kick nach einer Verwarnung und die Bewerbungsentscheidung (Einladung, Einstellung, Ablehnung). Jetzt werden nur noch die eigenen Änderungen in den aktuellen Dateistand geschrieben (`track_member_entry` bzw. gezielte Einzeleinträge unter `_io_lock`).
- **Job-Überwachung:** Sechs Hintergrundschleifen liefen ohne Eintrag im Job-Register: Abmeldungs-Ablauf, TeamOS-Housekeeping, Social-Promo-Abruf, Teamliste, Ticket-Panels/-Automatik und Verifikations-Erinnerung. Ihre abgefangenen Fehler tauchten weder im Systemstatus noch in `/healthz` (`jobs_failing`) auf. Sie werden jetzt erfasst, ohne im Wartungsmodus zu pausieren (unverändertes Verhalten). Außerdem setzte `pulse_jobs.job()` „zuletzt OK“ auch dann, wenn der Lauf einen abgefangenen Fehler über `record_error` gemeldet hatte, und verdeckte ihn so. Ein Test verlangt jetzt `@tracked` für jede `@tasks.loop`.

- **Sicherheit (Container → Host):** Über den Bind-Mount `./:/app` konnte der Container (UID 1000) `.git/`, `compose.yaml` und die Deploy-/Boot-Skripte verändern – Dateien, die root auf dem Host ausführt oder einliest (z. B. `core.fsmonitor`/Git-Hooks bei `git status`/`git merge`, eine neue `compose.override.yaml` bei `docker compose up`). Ein kompromittierter Pulse-Prozess hätte so root-Rechte erlangen können. Diese Pfade sind im Container jetzt schreibgeschützt, und alle root-Skripte sowie der Host-Agent lesen ausschließlich `compose.yaml`. Laufzeitdaten bleiben unverändert am selben Ort. Die CI prüft die Mounts mit `docker compose config`.

- **Backup – Wartemusik:** Die im Dashboard hochgeladene Voice-Support-Wartemusik (`assets/support_wait.mp3/.ogg/.wav`) war in keinem Komplett-Backup enthalten. Sie wird jetzt gesichert und wiederhergestellt.
- **Restore-Test = echte Probewiederherstellung:** `pulse_backup.restore_test` (wöchentlich, im Systemstatus) prüfte bisher nur Prüfsummen und die Datenbank-Integrität. Jetzt wird das ganze Archiv mit denselben Routinen wie beim echten Restore in ein Temp-Verzeichnis wiederhergestellt: Integrität vor und nach dem Kopieren, Tabellen- und Zeilenzahl, JSON-Gültigkeit, Prüfsumme jeder Datei, und jeder Eintrag braucht ein Wiederherstellungsziel. Die Live-Daten bleiben unberührt; ein Test belegt, dass `pulse.db` nicht verändert wird, obwohl der echte Restore sie über `PULSE_DB_PATH` adressiert.
- **CI/Deploy:** Das Audit, das den Deploy blockiert, prüft jetzt `requirements.lock` (Inhalt des Images) statt `requirements.txt`. Ein manueller Deploy bricht ab, wenn er nicht von `main` gestartet wurde.

- **Behoben (Deploy):** Schlug in `deploy/remote_deploy.sh` der Image-Build fehl (Netzwerk, PyPI, Speicherplatz), brach das Skript nach `git reset --hard <ziel>` ab. Der alte Container lief weiter, der Checkout stand aber schon auf dem neuen Commit: Der nächste Deploy meldete „läuft bereits“, und ein VPS-Neustart hätte ungetesteten Code gestartet. Build und Start sind jetzt getrennt; ein fehlgeschlagener Build setzt den Checkout auf den laufenden Commit zurück, ein fehlgeschlagener Start löst den normalen Rollback aus. Neue Laufzeittests führen das Skript mit nachgebildetem `git`/`docker` aus.
- **Reproduzierbares Image:** Das Dockerfile installiert jetzt exakt die hash-geprüften Versionen aus `requirements.lock` statt der Bereiche aus `requirements.txt`; auch der CI-Job `syntax` testet genau diese Versionen. Ein Test schlägt fehl, wenn eine Dependabot-Erhöhung in `requirements.txt` nicht mehr zur Lock-Datei passt (dann Lock neu erzeugen, Befehl im Dateikopf).
- **CI:** neuer Job „Docker-Image bauen“ (Build, Importprüfung, ffmpeg, kein Root – ohne Push); `gitleaks/gitleaks-action` auf die unveränderliche Commit-SHA von v3.0.0 fixiert.
- **Neustart nach Absturz/OOM (optional):** `scripts/pulse-crash-restart.sh` mit `systemd/pulse-crash-restart.{service,timer}` startet einen unerwartet beendeten Container wieder (Exit ≠ 0 oder OOM), nie während Boot-Update oder Deploy (gemeinsame Sperre mit `remote_deploy.sh`), höchstens 3-mal pro Stunde, pausierbar. `restart: "no"` bleibt, damit beim Boot kein alter Stand vorläuft. Installation: `VPS_DEPLOYMENT.md` → „Neustart nach Absturz oder OOM-Kill“.
- **Speicher:** Voice-Support-Fall-Locks sind auf 200 begrenzt (nur freie Locks werden verworfen). Rechte-Test prüft jetzt auch GET-Routen mit Pfadparametern ohne Login.

- **RAM-Budget passend zum 2-GiB-VPS:** Docker-Limit auf 768 MiB RAM plus bis zu 256 MiB zusätzlichen Swap gesetzt. Die gemeinsame Schutzrichtlinie verwendet 500/620/700 MB als Warn-/Kritisch-/Notfall-Schwellen; alte 180/210/230/250-MB-Anzeigen wurden daran angeglichen.

- **Behoben (Deploy):** `deploy/remote_deploy.sh` und `deploy/rollback_code.sh` werden per `bash -s` über die Standardeingabe ausgeführt (GitHub-Workflow, manueller SSH-Befehl). `docker compose exec/run` las dieselbe Eingabe mit und verschluckte den Rest des Skripts – der Deploy endete nach dem Backup ohne Fehlermeldung und ohne Update. Alle `docker compose`-Aufrufe lesen jetzt aus `/dev/null`; Regressionstest in `tests/test_deploy_config.py`. Außerdem brach der Deploy als `root` vor `git reset` ab („dubious ownership“), weil das Skript den Ordner dem Container-Benutzer (UID 1000) übergibt; beide Skripte erlauben den Checkout jetzt nur für ihre eigenen Git-Aufrufe (`safe.directory` per Umgebung, keine globale Git-Konfiguration).

### Anti-Nuke Control Center & Automationen

> **Hinweise nach dem Update:**
> - Bestehende Anti-Nuke-Konfigurationen arbeiten unverändert weiter: ohne gespeicherten Modus gilt eine sanktionierende Reaktion als „Aktiver Schutz“, „Nur melden“ als „Alarmmodus“. Neue Installationen bleiben **aus**; das erste Einschalten startet im **Alarmmodus**, der aktive Schutzmodus muss ausdrücklich bestätigt werden.
> - Das bisherige Zählen (alle Ereignisse gemeinsam, `action_limit`/`window_seconds`/`response`) lebt als **„Globale Standardregel“** weiter. Ein Ereignis mit eigener Regel zählt nur noch dort.
> - Ausführungsverlauf der Automationen: höchstens 500 Einträge **pro Automation** (ältere Einträge werden beim nächsten Lauf entfernt).

- **Verwaltung → Sicherheit** (`/admin/security`): neues **Anti-Nuke Control Center** – Status (Deaktiviert/Alarmmodus/Aktiver Schutz), aktive Regeln, Vorfälle, letzte Bedrohung und Maßnahme, Alarmkanal, benötigte Bot-Rechte je nach Regeln, Hinweise auf fehlerhafte Werte, letzte Änderung und Änderungsverlauf.
- **Individuelle Regeln** (`config.json → pulse_antinuke.rules`, rückwärtskompatibel): je Regel Ereignis(se), Schwelle 1–50, Zeitfenster 3–600 s, Cooldown, Schweregrad, Testmodus, eigene Ausnahmen und eine Aktionskette aus fester Liste (Protokoll, Alarm, Verwaltungsrolle erwähnen, Admin-Inbox, Notfall-Lockdown, Rollen entziehen, Kick, Bann). Eigener Zähler pro Regel und verantwortlicher Person, jede Audit-Log-Aktion zählt einmal; Vorlagen, Live-Vorschau in Klartext, Simulation ohne Wirkung. Kick/Bann/Lockdown müssen beim Speichern bestätigt werden.
- **Neue Ereignisse:** Kanal erstellt, kritische Kanaleinstellung, Rolle erstellt, gefährliche Rolle vergeben, Servereinstellungen geändert.
- **Notfall-Lockdown:** entzieht @everyone in ausgewählten Kanälen Schreiben/Reaktionen/Threads bzw. Verbinden/Sprechen, speichert die vorherigen Rechte und stellt sie per Dashboard genau wieder her. Gelöschte Kanäle oder Rollen werden nicht wiederhergestellt.
- **Sicherheit:** doppelte Banns über mehrere Regeln verhindert (Aktions-Cooldown), Serverinhaber/Pulse nie sanktioniert, abgelehnte Discord-Aktionen werden als fehlgeschlagen protokolliert, übrige Schritte laufen weiter. Speichern mit Revisionsprüfung (kein Überschreiben fremder Änderungen), ungültige gespeicherte Regeln bleiben erhalten und werden angezeigt.
- **Automationen** (`/ultimate/automations`, gleiche Engine): Editor Wenn → Und → Dann mit bis zu 6 Aktionen, neue Auslöser „Anti-Nuke-Regel ausgelöst“ und „Sicherheitsereignis erkannt“ (mit Mindestanzahl, Zeitraum, Gruppierung je Person), neue Aktionen Aktivitätsprotokoll, Sicherheitsmeldung, Verwaltungsrolle, Lockdown. Bearbeiten, Testlauf, Jetzt ausführen, Löschen (mit Bestätigung), Filter/Sortierung, Fehlerprüfung, Verlauf mit Schritt-Ergebnissen, Laufzeit und ausführender Person. Sicherheits-Automationen nur für Administratoren. `POST /ultimate/automations/create` lehnt unbekannte Aktionen/Auslöser jetzt ab.
- **Tests:** `tests/test_antinuke_control_center.py`, `tests/test_automation_center.py`; Route-Snapshot und `docs/ROUTEN.md` neu erzeugt.

- **Neu:** `deploy/vps_bootstrap.sh` richtet einen frischen Ubuntu-24.04-VPS einmalig ein: Updates, automatische Sicherheitsupdates, Docker/Compose, 2 GiB Swap, Firewall (SSH/80/443, SSH-Port wird automatisch erkannt), fail2ban, Checkout und Rechte für UID 1000. Wiederholbar; Laufzeitdaten bleiben unangetastet, Pulse wird nicht gestartet. Anleitung: `VPS_DEPLOYMENT.md` §0.
- **`/healthz`** meldet zusätzlich `gateway_latency_ms` und `memory_mb` (Container-RAM). Der Statuscode (200 nur, wenn Bot, Server und Datenbank bereit sind) bleibt unverändert, Deploy-Rollback und Docker-Healthcheck verhalten sich wie bisher.
- **`.gitattributes`** erzwingt LF für Shell-Skripte, Dockerfile, Caddyfile und YAML – ein unter Windows gespeichertes CRLF hätte `remote_deploy.sh` auf dem VPS abbrechen lassen.
- **O-07 Systemalarme:** fehlgeschlagene Hintergrundjobs, Auto-/Komplett-Backups, Restore-Tests und eine nicht erreichbare Datenbank melden sich gedrosselt (je Ursache höchstens alle 30 Minuten, max. 20 wartende, 5 pro Minute, ohne Erwähnungen) im optionalen `PULSE_SYSTEM_ALERT_CHANNEL_ID`. Gesendet wird von der bestehenden 60-s-Automationsschleife (`pulse_alerts.py`), kein neuer Hintergrundprozess. `/healthz` meldet zusätzlich `last_job_ok` und `jobs_failing`; der Statuscode bleibt unverändert.
- **Behoben (Windows-Konsole):** Statusmeldungen mit Emoji lösten auf einer cp1252-Konsole `UnicodeEncodeError` aus – u. a. scheiterte dadurch die Registrierung von Pulse Pro beim Start, und 44 Tests fielen lokal aus. Nicht darstellbare Zeichen werden jetzt ersetzt (`pulse_logging.safe_console`).
- **A-04:** `pulse_ultimate` und `pulse_next` legen `attachments/` und `backups/` nicht mehr beim Import an, sondern beim Start (`init_runtime`) und dort, wo eine Datei geschrieben wird.
- **Behoben (Tickets):** konnte Discord den Kanal eines geschlossenen Tickets nicht löschen (z. B. fehlendes Recht „Kanäle verwalten“), blieb er bisher kommentarlos offen. Jetzt: Hinweis im Kanal, Ereignis `ticket_channel_delete_failed` und Systemalarm. Ein bereits gelöschter Kanal gilt weiter als Erfolg.
- **Behoben (Dateigriffe):** Transkript- und Verifizierungs-Banner-Dateien wurden nach fehlgeschlagenem Versand nicht geschlossen; unter Windows blieben sie dadurch gesperrt.
- **P-10:** ein fehlgeschlagener Sitzungs-Widerruf (Teamaustritt, Logout) landet jetzt im Fehlerprotokoll des Systemstatus statt verschluckt zu werden.
- **Sicherheit (CodeQL, ReDoS):** Die Link-/Domain-Regeln von AutoMod nutzten ein Muster mit quadratischer Laufzeit. Eine präparierte Nachricht („www.-www.-…“, 100 000 Zeichen) blockierte den Bot rund 109 s, jetzt sind es 12 ms. Erkannte Hosts sind unverändert (Vergleich alt/neu und Regressionstest).
- **Moderations-Log:** Beim Entladen des Cogs werden geplante Sammel-Sendungen abgebrochen, statt danach noch auszulösen.
- **Behoben:** das README-Gate `python tests/test_pulse_intelligence.py` fand das Modul nicht, wenn es direkt gestartet wurde.
- **Tests:** der Bash-Syntaxtest überspringt den WSL-Platzhalter ohne Distribution, statt fehlzuschlagen, und prüft jetzt beide Deploy-Skripte.

### Aus `verbesserung/phase-6-bot` übernommen und an diesen Stand angepasst

> **Hinweise nach dem Update (E-2):**
> - Vergessene Schichten (nach 24 h automatisch beendet) zählen **0 Stunden**, bis eine höherrangige Führungskraft die echte Dauer in der Teamakte bestätigt. Das gilt auch für **ältere Einträge**, die bisher bis zu 24 h gutgeschrieben hatten – Wochen-, Monats- und Gesamtstunden können deshalb sinken. Gespeichert wird nichts gelöscht; die bisherige Dauer bleibt im Eintrag.
> - `MAX_SHIFT_HOURS` (Standard 12) ist jetzt die Obergrenze für eine solche Bestätigung und wird nicht mehr ignoriert.

- **E-2 Schichtgutschrift:** neue Route `POST /shift/history/confirm-duration` (Recht „Befördern“ und höherer Rang oder Admin, nicht für die eigene Schicht, Pflichtgrund, einmalig, Audit-Log) und Bereich „Automatisch beendete Schichten“ in der Teamakte mit der gemessenen Zeit als Hilfe. Alle 17 Leser der Schichtdauer (Wochenwerte, Teamakte, Zeitleiste, Analytics, Erfolge, Cockpit, Startseite, Suite, Heatmap, Beförderungs-Reife, „Mein Monat“, Command Center) zählen einheitlich über `credited_shift_seconds`. Abweichend von phase-6-bot: eine beim Team-Austritt beendete Schicht unter 24 h behält ihre echte Dauer, und die Bestätigungsobergrenze folgt wirklich `MAX_SHIFT_HOURS`.
- **O-06 Konfigurationsprüfung:** `pulse_env_validation.py` prüft beim Start (vor dem Import von `webserver`) und im Systemstatus alle gesetzten optionalen Werte gegen die Bereiche, die der Code tatsächlich anwendet – Namen und Bereiche, nie Werte. Erkennt auch `SYNC_WARN_ROLES=true` (würde als „aus“ gelesen). `.env.example` dokumentiert jetzt alle im Code gelesenen Variablen (neue Einträge auskommentiert, Verhalten unverändert); RAM-Schwellen-Kommentar auf 350/420/470 MB korrigiert.
- **DOC-02/DOC-03:** `docs/ARCHITEKTUR.md` (Mermaid-Übersicht, Verantwortlichkeiten, Regeln im Code) und `docs/BETRIEB.md` (Start, Health-Check, Backup/Restore, Deploy/Rollback, Wartungsmodus, Schicht-Bestätigung, Fehlersuche) – auf diesen Stand geprüft statt der veralteten Fassung (dort fehlten u. a. Wartungsmodus und abgesicherter Deploy).

## Version 7.17.0 – Server Control Center (Oktober 2026)

> **Hinweise nach dem Update:**
> - Neue Seite **Verwaltung → Serververwaltung → Server Control Center** (`/admin/server`). Sichtbar für Serverinhaber/Discord-Administratoren und für Teamrollen bzw. Dashboard-Profile mit dem **neuen Recht `can_manage_server`** („Server Control Center“). Das Recht ist überall **aus**, bis es ausdrücklich gesetzt wird; Leitung (`can_promote`) erbt es nicht.
> - Ohne den neuen **Host-Verwaltungsdienst** zeigt die Seite Container-, Git- und Deploy-Werte als „nicht verfügbar“ und sperrt Deploy, Neustart und Rollback (nie als Erfolg gemeldet). Einrichtung auf dem VPS: `docs/SERVER_CONTROL_CENTER.md`. Neue optionale Variablen: `PULSE_HOST_AGENT_URL`, `PULSE_HOST_AGENT_TOKEN`, `PULSE_GITHUB_REPO`.

- **Server Control Center** mit Tabs Übersicht (echte Live-Werte: Version/Commit, Bot, Gateway-Latenz, Datenbank, RAM per cgroup, Speicherplatz, Backups, Jobs; Host-/Container-Werte über den Host-Dienst; fehlende Messwerte ausdrücklich „nicht verfügbar“), Live-Konsole, Container, Deployment, Backups und Diagnose.
- **Live-Konsole:** Container-Logs (Host-Dienst) bzw. Pulse-Anwendungsprotokoll per SSE mit Pause/Fortsetzen, abschaltbarem Auto-Follow, freiem Scrollen trotz neuer Zeilen, Filter Fehler/Warnung/Info, Suche mit Hervorhebung, Zeitstempel, Zeilenzähler, Kopieren und Download, Verbindungsstatus mit automatischem Reconnect (Backoff). Feste Befehlsliste `help, status, health, logs [n], ram, disk, version, backup, update, restart, sync, cancel, clear` mit Verlauf (↑/↓) und Abbrechen; `backup/update/restart` öffnen den Bestätigungsdialog. Begrenzte Puffer (Browser 2000 Zeilen, Server 500 Einträge), Streams je Person (2) und gesamt (6) begrenzt und nach 15 min erneuert.
- **Container/Deployment/Rollback** über den neuen eingeschränkten Host-Dienst `deploy/pulse_host_agent.py` (systemd-Unit `systemd/pulse-host-agent.service`, Standard Unix-Socket im Pulse-Ordner – kein Netzwerkport, keine Firewall-Änderung; Token-Auth; feste Aktionen deploy/restart/rollback/healthcheck; kein `shell=True`). Deploy nutzt das vorhandene `deploy/remote_deploy.sh` (verifiziertes Backup, nur Fast-Forward, Build, Healthcheck, automatischer Rollback), bricht bei lokalen Änderungen, falschem Branch, unvollständigem Merge/Rebase, fehlendem Fast-Forward oder geändertem GitHub-Stand seit der Vorschau ab und meldet Erfolg erst, wenn der installierte Commit stimmt und der wiederholte Healthcheck (3× in Folge) besteht. Neues `deploy/rollback_code.sh` setzt nur den Code auf einen früheren Commit des installierten Verlaufs zurück (vorher verifiziertes Backup, Daten unverändert; bei ungesundem Altstand automatisch zurück). Ein Vorgang gleichzeitig, Doppelklick-Schutz, Abbruch nur vor Abschluss des Backups.
- **Backups:** Liste inkl. Sicherungen vor Deploy/Rollback, Prüfsummen-Verifikation je Backup, „Backup erstellen“ meldet Erfolg erst nach bestandener Verifikation; Wiederherstellen über die vorhandene Probelauf-Vorschau.
- **Diagnose:** Befunde mit Zeitpunkt, Komponente, Ursache (bestätigt gemessen vs. Vermutung) und Empfehlung.
- **Sicherheit:** jede Route prüft `can_manage_server` serverseitig; verändernde Routen nur per JSON (zusätzlich zur Same-Origin-Prüfung), Rate-Limits, Bestätigungswörter `DEPLOY`/`NEUSTART`/`ROLLBACK`, Audit-Log mit Person, Aktion, Ergebnis und Grund. Tokens/Passwörter/Webhooks werden in Logs, Ausgaben und Downloads geschwärzt (Host-Dienst und Dashboard).
- **Behoben (Backups):** Sicherungen vor einem Deploy (`pulse_full_predeploy_*`) passten nicht zum Namensmuster und waren im Dashboard unsichtbar und nicht wiederherstellbar. Jetzt gelistet und markiert („VOR DEPLOY“).
- **Neu (Backups):** Unter `/backups` lässt sich die **einzige** Komplett-Sicherung, die die Prüfsummenkontrolle besteht, nicht mehr löschen.
- **Behoben (Live-Konsole `/admin/console`):** Ausgaben zeigten `\n` statt Zeilenumbrüchen; Fehler des nicht propagierenden `pulse`-Loggers fehlten im Live-Protokoll.
- **Navigation:** neue Sidebar-Gruppe „Serververwaltung“ (Server Control Center, Live-Konsole, Systemstatus, Backups). Bestehende Seiten und Routen bleiben unverändert erreichbar.
- **Tests:** `tests/test_server_control.py` (46 Tests: Rechte inkl. direkter API-Aufrufe, Befehls-/Parametervalidierung, keine Shell, keine Secrets, SSE mit Zeitlimit/Abbruch/Stream-Limit, Parallelität, Deploy-Abbruch bei unsicherem Git-Zustand, Build-/Healthcheck-Fehler, transparente Rollback-Fehler, Backup-Verifikation, Navigation). Route-Snapshot und `docs/ROUTEN.md`/`docs/JOBS_UND_RECHTE.md` neu erzeugt (enthält auch die zuvor fehlenden Live-Konsolen-Routen).

## Version 7.16.0 – Sicherheit: AutoMod & Anti-Nuke in der Verwaltung (Oktober 2026)

> **Hinweise nach dem Update:**
> - Neue Seite **Verwaltung → Sicherheit** (`/admin/security`, nur Administratoren). `/security` leitet dorthin weiter; das alte Formular speichert weiterhin, ohne neue Einstellungen zurückzusetzen.
> - Bestehende Anti-Nuke-Konfigurationen behalten die Reaktion **Ban**. Empfohlen: auf **Quarantäne** umstellen (umkehrbar).
> - Für Quarantäne braucht der Bot „Rollen verwalten“ und eine Bot-Rolle über den zu entziehenden Rollen. Die Seite zeigt fehlende Rechte und Hierarchielücken live an.

- **AutoMod:** Modus „Nur beobachten“ zum gefahrlosen Einstellen. Neue Regeln „Übermäßige Großschreibung“ und „Link außerhalb der Freigabeliste“. Nachrichtenflut und Wiederholungen sind einstellbar. Eskalation: Warnung, danach Timeouts mit Verdopplung bis zu einem Maximum. Ausnahmen per Rollen-, Kanal- und Kategorie-Auswahl. Bearbeitete Nachrichten werden ebenfalls geprüft.
- **Anti-Nuke:** Reaktion wählbar (nur melden, Quarantäne, Kick, Ban). Die Quarantäne entzieht nur Rollen mit gefährlichen Rechten und speichert sie, sodass sie sich mit einem Klick und Pflichtgrund zurückgeben lassen. Optional werden Bots sofort entfernt, wenn eine nicht freigegebene Person sie hinzufügt. Administratoren werden in der Pulse-Inbox benachrichtigt.
- **Dashboard:** Schutzwert, Bereitschaftsprüfung (Bot-Rechte, Rollenhierarchie, Alarmkanäle), 7-Tage-Statistik, Regeltester (speichert nichts), Quarantäne-Liste und Vorfallprotokoll. Jede Änderung steht im Audit-Log.
- **Behoben (Anti-Nuke):**
  - Änderungen an Kanalberechtigungen (Audit-Typ `overwrite_*`) wurden nicht erkannt.
  - Bei Webhook-Wellen zählte nur ein Eintrag je 20 s, außerdem entstanden 3 Audit-Log-Abfragen pro Ereignis.
  - Eine einmal behandelte Person wurde bis zum Neustart nie wieder geprüft; jetzt gilt eine begrenzte Abkühlzeit.
- **Behoben (AutoMod):** Der Spam-Detektor hielt Klartext im RAM, jetzt nur noch Prüfsummen.
- **Sicherheitsprüfung:**
  - `Origin: null` und Cookie-POSTs ohne Origin/Referer werden abgelehnt (CSRF-Härtung).
  - Den Export fremder Teamakten (`/ultimate/person/{id}/export`) dürfen nur noch Leitung und Administratoren abrufen.
- **Merge mit main:**
  - Deploy über `deploy/remote_deploy.sh` mit den Prüfungen aus main: nur main-Commits, kein Downgrade, keine lokalen VPS-Änderungen.
  - `compose.yaml` bindet standardmäßig an 127.0.0.1.

## Version 7.15.0 – Phase 6: Discord-Bot – Bedienung & Funktionen (Oktober 2026)

Details und Testnachweise: `docs/PHASE6_BERICHT.md`, Plan: `docs/VERBESSERUNGSPLAN.md`.

> **Hinweise nach dem Update:**
> - Pulse synchronisiert die Slash-Befehle einmal neu. Neue Gruppen `/team`, `/setup`, `/dienst`, `/ticket`, `/mod` erscheinen; alle alten Befehlsnamen funktionieren weiter. Einrichtungsbefehle sehen normale Mitglieder nicht mehr.
> - `/promote` verlangt jetzt eine Probezeit (3/7 Tage), wie im Dashboard.
> - Für Täter im Moderations-Log braucht der Bot „Audit-Log anzeigen“, für `/mod` die passenden Discord-Moderationsrechte.
> - Neue optionale `.env`-Werte: `PULSE_RAID_WATCH` und die Raid-Schwellen (siehe `.env.example`).

- **Eine Logik für Teamaktionen (BOT-05):** Warnen, Rücknahme, Beförderung und Degradierung laufen im Dashboard und per Slash gleich. Behoben: `/warn-remove` hob Sperren nicht auf, `/promote` ohne Probezeit, `/warn` ohne Dauer/Beweis/DM/Eskalation.
- **Buttons & Pings (BOT-01):** Fehlermeldungen mit Fehler-ID, Doppelklick-Sperre; `@everyone`/Rollen-Pings nur noch, wo sie gewollt sind.
- **Dienst in Discord (BOT-03):** `/dienst start|pause|weiter|ende|status` und ein Dienst-Panel; zweite Erinnerung 4 h vor dem Auto-Ende.
- **Befehle (BOT-04):** Gruppen, `/pulse-hilfe` aus dem Befehlsbaum, Verwaltungsbefehle ausgeblendet.
- **Ruhezeiten (BOT-12):** Erinnerungs-DMs nicht zwischen 23 und 8 Uhr, danach gebündelt.
- **Bot-Status (BOT-13):** „N im Dienst · M Tickets offen“ an einer Stelle.
- **Discord-Panels (BOT-14):** Übersicht mit Status, Link und Neuveröffentlichen.
- **Frühwarnung (BOT-08):** Alarm bei Beitrittswellen, neuen Konten, Massen-Erwähnungen und Kopier-Spam, ohne automatische Änderung.
- **Protokollierung (BOT-02):** gelöschte Nachrichten, Beitritt/Austritt mit Kontoalter, Bans/Kicks/Timeouts mit Täter, Rollen, Kanäle, Voice; eigene Kanäle je Kategorie, Ignorierlisten, Sammelversand.
- **Tickets (BOT-06):** Schnellantworten, Übergabe mit Pflichtnotiz, Ticket-Sperre, Tags, Bewertungsauswertung, lesbare Transkripte.
- **Voice-Support (BOT-07):** Warteposition und Wartezeit-Schätzung, „Ticket statt Warten“, Supporter-Statistik, Audio-Hinweis.
- **Bürger-Moderation (BOT-09):** `/mod warn|timeout|kick|ban|akte` mit Fallakte (Pulse-Recht und Discord-Recht nötig).
- **Bewerbungen (BOT-10):** Vorlagen, Eingangs-DM, Gesprächstermin mit Kalendereintrag und Erinnerung.
- **On-/Offboarding (BOT-11):** Checklisten bei Teambeitritt und -austritt, Mentor.
- **Review-Fixes:** Der Log-Versand bleibt nach Fehlern nicht mehr stehen, die DM-Warteschlange verliert nichts, abgelaufene `/mod`-Bans heben keine fremden Bans auf, u. a.

## Version 7.15.2 – Live-Konsole stabilisiert (Oktober 2026)

- **JSON-Antworten funktionieren:** Der geschützte Live-Konsolenbereich importiert JSONResponse explizit; Protokollabfrage und freigegebene Befehle stürzen dadurch nicht mehr mit NameError ab.
- **Routenprüfung aktualisiert:** Der Snapshot erfasst die im Adminbereich ergänzten Konsolenrouten und schützt sie weiterhin vor unbeabsichtigten Route-Änderungen.


## Version 7.15.1 – Webbasierte Administrator-Live-Konsole (Oktober 2026)

- **Verwaltung → Live-Konsole:** Geschützter Bereich mit automatisch aktualisierten Python-Anwendungslogs und Befehlsausgabe.
- **Sichere Befehle:** `help`, `status`, `health`, `version`, `logs`, `sync`; keine beliebige Shell-Ausführung über HTTP.
- **Schutz:** Administratorprüfung auf jeder Route, Begrenzung der Befehlsrate, streng begrenzter Logpuffer und Audit-Log für Befehle.
- **Hinweis:** Die Konsole zeigt Anwendungslogs ab Aktivierung. Vollständige Docker-Startlogs bleiben über die Serverkonsole verfügbar.


## Version 7.15.0 – Administrator-Live-Konsole (Oktober 2026)

- **Neue Verwaltungsseite:** Live-Konsole unter Verwaltung → Live-Konsole, ausschließlich für serverseitig autorisierte Administratoren.
- **Befehlszeile:** Freigegebene Befehle `help`, `status`, `health`, `version`, `logs` und `sync`; Slash-Command-Synchronisierung wird begrenzt und auditiert.
- **Live-Protokoll:** Letzte Prozess-Logmeldungen werden in einem begrenzten Ringpuffer angezeigt und automatisch aktualisiert.
- **Sicherheit:** Keine beliebige Shell-Ausführung aus dem Web-Dashboard; Eingaben werden gegen eine feste Allowlist geprüft und pro Benutzer rate-limitiert.
- **Tests:** Zugriffsschutz, Befehls-Allowlist, Version, Status, Sync-Schutz und Logpuffer werden geprüft.

## Version 7.14.7 – Automatisches VPS-Update beim Neustart (Oktober 2026)

- **GitHub wird beim VPS-Start abgeglichen:** Ein systemd-Dienst lädt `main`, übernimmt ausschließlich sichere Fast-Forward-Änderungen und baut Pulse bei neuem Code erneut.
- **Kontrollierter Start:** Docker startet den Bot nicht vor dem Update. Der systemd-Dienst startet Pulse danach und wartet auf den Healthcheck.
- **Sicherheit:** Lokale Änderungen brechen das Update ab, Runtime-Daten und die lokale Wartemusik werden vor Codeänderungen gesichert; bei einem fehlerhaften Update wird der vorherige Commit wiederhergestellt.
- **Manueller Lauf:** `systemctl restart pulse-github-update.service` startet denselben Updateablauf ohne VPS-Neustart.

## Version 7.14.6 – Manuelle Teamnamen & echter Abmeldestatus (Oktober 2026)

- **Eigene Discord-Namen bleiben erhalten:** Manuelle Nickname-Änderungen werden als neue Namensbasis übernommen, auch wenn der Rangpräfix gleich bleibt. Pulse setzt danach weiterhin den richtigen Präfix entsprechend der höchsten Rolle.
- **Abmeldezusatz an Abmeldung gekoppelt:** „| Abgemeldet“ wird anhand des Abmeldungseintrags in Pulse gesetzt oder entfernt und nicht allein aus einem frei editierbaren Nickname abgeleitet.
- **Abmeldung beenden ohne Namens-Rollback:** Beim Zurückmelden wird nur der Abmeldezusatz entfernt. Ein während der Abmeldung geänderter Name wird nicht mehr durch den alten gespeicherten Namen ersetzt.
- **Regressionstests:** Manuelle Namensänderung, Zusatz ohne echte Abmeldung und Namensänderung während einer Abmeldung.

## Version 7.14.5 – Nachholbare Warnrollen-Synchronisierung (Oktober 2026)

- **Discord-Mitglieder werden bei Cache-Lücken nachgeladen:** Vor einem Warnrollen-Abgleich versucht Pulse, das Mitglied direkt von Discord abzurufen. Bereits aus der Datenbank abgelaufene Warnungen bleiben für die Synchronisierung vorgemerkt.
- **Fehler werden nicht still vergessen:** Bei vorübergehenden Discord- oder Rollenfehlern bleibt der Abgleich offen und wird beim nächsten Kontrolllauf erneut versucht. Mitglieder, die den Server nachweislich verlassen haben, werden nachvollziehbar als übersprungen markiert.
- **Regressionstests** prüfen Cache-Lücken und erfolgreiche Wiederholung nach einem vorübergehenden Abruffehler.

## Version 7.14.4 – Zuverlässiger Ablauf von Team-Warnungen (Oktober 2026)

- **Alte Warnungen werden nicht mehr dauerhaft:** Aktive Warnungen ohne gespeichertes Ablaufdatum erhalten bei der Migration automatisch eine Frist. Ist das Ausstellungsdatum bekannt, werden sie anhand dieses Datums eingeordnet; Warnungen ohne eigene Dauer verwenden sieben Kalendertage (Ausstellungstag zählt als Tag 1). Eine Warnung vom 16.10.2026 läuft dadurch am 22.10.2026 ab.
- **Bestehende Fristen bleiben erhalten:** Gespeicherte Ablaufzeitpunkte werden nicht verändert. Bei Datensätzen, die bereits eine Dauer, aber kein Ablaufdatum enthalten, wird die gespeicherte Dauer ausgehend vom Ausstellungsdatum berücksichtigt.
- **Unbekanntes Ausstellungsdatum:** Für aktive Altwarnungen ohne lesbares Datum wird eine einmalige siebentägige Übergangsfrist ab Migration gesetzt und gespeichert, statt das Alter zu erraten.
- **Automatische Folgen:** Der bestehende Fünf-Minuten-Housekeeping-Lauf deaktiviert abgelaufene Warnungen, synchronisiert die Discord-Warnrollen und prüft temporäre Warn-Folgen. Warnungsdatensätze bleiben zur Nachvollziehbarkeit in der Historie; sie zählen nach Ablauf nicht mehr als aktiv.
- **Regressionstests:** Abdeckung für Warnungen vom 16.10., vorhandene Ablaufzeiten, vorhandene Dauer ohne Ablaufzeit und undatierte Altwarnungen.

## Version 7.14.3 – Rollenverwaltung & Team-Kick (Oktober 2026)

- **Rollenverwaltung repariert:** Discord-Rollen-IDs werden im Browser als Zeichenketten verarbeitet. Große Snowflake-IDs werden nicht länger gerundet; Auswahl, geplante Änderungen und Formularübermittlung stimmen wieder überein.
- **Einheitlicher Team-Kick:** Dashboard, freigegebener `/team-kick`/`/team-exit`, automatischer Team-Kick nach fünf Team-Warnungen und Teamler-Schutz entfernen alle verwaltbaren Rollen bis auf die Bürgerrolle `1531303733311307997` und Ex-Teamler-Rolle `1489912887949394082`.
- **Dauerhafte Entfernung bei Warnstufe 5:** Das Auslaufen der Warnungen stellt die vorherige Teamrolle nicht mehr automatisch wieder her. Eine erneute Aufnahme ins Team muss bewusst durch die Führung erfolgen.
- **Sicherheitsprüfung:** Vor dem Rollenreset prüft Pulse Rollenverwaltung und Hierarchie. Wenn eine Rolle nicht entfernt werden kann oder eine Pflichtrolle fehlt, wird der Vorgang abgebrochen und der konkrete Grund angezeigt; der Server-Kick bleibt davon getrennt.

## Version 7.14.2 – VPS-RAM-Budget (Oktober 2026)

- **Docker-Speicherbudget:** Für den VPS mit 2 GiB RAM auf 512 MiB Container-RAM und maximal 768 MiB Gesamtbudget aus RAM plus Swap angehoben.
- **RAM-Schutz und Diagnose:** Warnung bei 350 MB, kritisch bei 420 MB, Notfallreserve bei 470 MB; Erholungsschwellen entsprechend angepasst. Dashboard, Discord-Diagnose und Alerts lesen die Werte aus einer gemeinsamen Konfiguration.
- **Betriebshinweis:** 2 GiB Host-RAM liegen weiterhin unter der empfohlenen Mindestgröße von 4 GiB. Bei dauerhaft hoher Auslastung ist ein Upgrade ratsam.

## Version 7.14.1 – Betrieb & Stabilität (Oktober 2026)

- **Discord-Slash-Befehl /ultimate:** öffnet das Command Center über einen sichtbaren Link und verwendet dieselbe Dashboard-Zugriffsprüfung wie /pulse. Der Befehl ist außerdem in /pulse-hilfe aufgeführt.
- **VPS-Speicherlimit:** Docker begrenzt Pulse auf 250 MiB RAM und maximal 350 MiB Gesamtbudget aus RAM plus Swap, passend zu den vorhandenen RAM-Warnschwellen.
- **Reverse-Proxy-Schutz:** Port 25095 wird nur an localhost gebunden; öffentlicher Dashboard-Zugriff erfolgt über Caddy/HTTPS.
- **Hinweis:** Der Moderations-Log-Kanal bleibt serverseitig in „Verwaltung → Discord-Auftritt“ zu konfigurieren. Er wird bewusst nicht auf einen beliebigen Kanal fest verdrahtet.

## Version 7.14.0 – Phase 5: Dashboard & Bedienung (Oktober 2026)

Details und Testnachweise: `docs/PHASE5_BERICHT.md`, Plan: `docs/VERBESSERUNGSPLAN.md`.

> **Hinweise nach dem Update:**
> - Nach dem Login öffnet sich jetzt **„Mein Pulse“** statt des Command Centers. Wer lieber eine andere Seite möchte, wählt sie unter „Mein Pulse → Meine Startseite“.
> - Dashboard-Sitzungen enden nach **24 h ohne Aktivität** (einstellbar über die neue optionale `.env`-Variable `PULSE_SESSION_IDLE_HOURS`). Bestehende Logins bleiben gültig.
> - Wer das Team verlässt (Team-Kick, Rollen entfernt, Server verlassen), wird beim nächsten Seitenaufruf abgemeldet.
> - Abmelden geht nur noch per Knopf (POST); alte `/logout`-Links zeigen eine Bestätigung.

- **Eigene Startseite (U-02).**
- **Systemstatus (U-12):** zeigt jetzt auch Discord-Latenz und Cogs, die nicht laden. Dazu kommen fehlende Zeitzonendaten, feste Rollen/Kanäle, die es nicht mehr gibt, die Rollenhierarchie des Bots und fehlende Pflicht-Einträge in `.env` (nur Namen, nie Werte).
- **Schneller und ohne Fremd-CDN (U-03):** das Dashboard-CSS ist vorgebaut und wird von Pulse selbst ausgeliefert (40 KB, gecacht). Optisch bleibt alles gleich, das Flackern beim Laden entfällt.
- **Benachrichtigungen (U-11):** in der Inbox Bereiche abwählen, optional Discord-DM, Ruhezeiten, Filter nach Bereich.
- **Sitzungen & API-Schlüssel (U-14):**
  - „Meine Sitzungen“ zeigt Geräte und letzte Aktivität. Man kann einzelne Geräte, alle anderen oder sich überall abmelden.
  - API-Schlüssel haben Bereiche, ein Ablaufdatum, „zuletzt benutzt“ und ein Limit von 120 Anfragen pro Minute. Bestehende Schlüssel funktionieren unverändert.
- **Listen (U-05):** Audit Center und Verwarnungszentrale sind jetzt seitenweise, mit CSV-Export. Das Audit Center erreicht mehr Historie, und die Warnsuche findet auch Namen mit „&“.
- **Teamakte (U-10):** neue Zeitleiste mit Warnungen, Schichten, Tickets, Aufgaben, Ereignissen und Notizen, filterbar. Sichtbar nur nach den bisherigen Rechten (E-3).
- **Live-Ansichten (U-08):** Ticket-Warteschlange und Voice-Warteraum aktualisieren sich live mit „zuletzt aktualisiert“. Der Teamstatus fragt in Hintergrund-Tabs nicht mehr ab.
- **Bedienung (U-04, U-06, U-07, U-09):**
  - Eingaben bleiben nach einem Fehler erhalten, Doppelklicks sind gesperrt, Fehlermeldungen bleiben stehen.
  - Bessere Tastatur- und Screenreader-Bedienung, größere Touch-Ziele auf dem Handy.
  - Einheitliche Leerzustände und relative Zeiten.
- **Sicherheit (U-13):** eine einheitliche Sicherheits-Middleware mit Content-Security-Policy-Basis und Herkunftsprüfung auch ohne Origin-Header.
- **Fehler behoben:**
  - `/stats` stürzte ab, solange in der Woche noch niemand Dienstzeit hatte.
  - Die Rückfragen „Melonly-Log löschen?“ und „Schicht wirklich beenden?“ erschienen nie.
  - Meldungen nach dem Speichern gingen auf Seiten mit Sprungmarke verloren.

## Version 7.13.0 – Phase 4: Architektur & Wartbarkeit (Oktober 2026)

Details und Testnachweise: `docs/PHASE4_BERICHT.md`, Plan: `docs/VERBESSERUNGSPLAN.md`.

> **⚠️ Rechteänderung – bitte nach dem Update unter „Einstellungen & Rechte“ prüfen:**
> - Dashboard-Rechte kommen **nur noch über Teamrollen** und die ihnen zugeordneten Dashboard-Profile. Bisher wirkten die Zusatzrechte (Ankündigungen, Übergaben, Beförderungsanträge, Teamstatus, Activity Check, Melonly-Kick/Ban/BOLO) auch über Rollen, die keine Teamrolle (mehr) sind – das war eine Sicherheitslücke und ist geschlossen.
> - **Nie konfigurierte Teamrollen** geben nur noch „Dashboard sehen“; „Analytics ansehen“ (inkl. Team-Exporte) nur noch, wenn es ausdrücklich gesetzt ist (Entscheidung E-4).
> - Admins und der Serverinhaber haben weiterhin alle Rechte; die Vererbung über das Beförderungsrecht ist unverändert.

- **Ein Rechte-Modell (A-03):** eine Stelle (`pulse_permissions.py`) berechnet alle Dashboard-Rechte samt Herkunft; kein Überschreiben zur Laufzeit mehr; Test-Matrix: ohne Login liefert keine Seite Inhalt und keine schreibende Route ändert etwas.
- **Fehler behoben:** Speichern einer digitalen Zwischenrolle endete nach dem Speichern mit einer Fehlerseite und ohne Audit-Eintrag.
- **Feste IDs zentral (A-09):** alle Kanal-, Rollen- und Server-IDs in `pulse_ids.py` (Werte unverändert, per Test gesichert).
- **Start ohne Import-Seiteneffekte (A-04, Teil):** Dateien und Tabellen werden beim Start angelegt; FastAPI-`lifespan` statt veralteter Start-Ereignisse.
- **Migrationen (A-05, Grundlage):** versioniert, einmalig, Sicherung vorher, bei Fehlern vollständig zurückgerollt.
- **Qualität (A-07, A-08):** `ruff` mit konservativem Regelset; CI installiert jetzt die Abhängigkeiten und prüft mit ruff; gemeinsame Discord-Testattrappen.
- **Systemstatus:** auch die Auto-Backup-Prüfung erscheint in der Job-Übersicht.
- **Vorbereitet:** Entscheidungsvorlage für doppelte Seiten (`docs/SEITEN_ALT_NEU.md`) – noch nichts zusammengeführt.

## Version 7.12.0 – Phase 3: Performance & Stabilität (Oktober 2026)

Details und Testnachweise: `docs/PHASE3_BERICHT.md`, Plan: `docs/VERBESSERUNGSPLAN.md`.

- **Schnelleres Dashboard (P-02, P-03, P-04):** Live-Zahlen höchstens alle 15 s für alle zusammen berechnet, keine Abfragen aus Hintergrund-Tabs, Backoff bei Fehlern; Wochenstunden in einem Durchlauf statt pro Mitglied; `config.json` nur bei Änderung neu gelesen.
- **Lesen ohne Schreiben (P-05):** Seiten speichern keine Schichten mehr; vergessene Schichten werden angezeigt und im Automatiklauf beendet.
- **Event-Loop (P-01):** Verzögerung wird gemessen (Warnung ab 250 ms, Systemstatus); 30 SQLite-Verbindungen werden jetzt sauber geschlossen.
- **Hintergrundjobs (P-06, P-07):** Registry ohne eigene Schleife mit Läufen, Dauer und letztem Fehler im Systemstatus; Automationszyklus verschluckt keine Fehler mehr; Hintergrundaufgaben gehen nicht verloren.
- **Nach Reconnects (P-08):** Start-Arbeit (Warnrollen-Abgleich, Security-Check, Honeypot-Karte) nicht bei jedem Reconnect.
- **Slash-Befehle (P-09):** Sync nur bei geändertem Befehlsbaum; Knopf „Jetzt synchronisieren“ im Systemstatus; `PULSE_FORCE_COMMAND_SYNC`.
- **Fehler (P-10, P-11, P-12):** Fehlerseite mit Fehler-ID statt „Internal Server Error“; robuster Discord-Login (Rate-Limit, Ausfall, Zeitüberschreitung); `logs/pulse.log` (max. 4 MB) und die letzten Fehler im Systemstatus.
- **Tickets (P-13):** Zwei schnelle Klicks erzeugen kein zweites Ticket; indizierte Suche nach offenen Tickets.
- **Speicher (P-14):** Systemstatus zeigt gemessenen Arbeitsspeicher, Mitglieder im Cache und Presence-Status.

## Version 7.11.0 – Phase 2: Datenintegrität, Backups, Datenschutz (Oktober 2026)

Details und Testnachweise: `docs/PHASE2_BERICHT.md`, Plan: `docs/VERBESSERUNGSPLAN.md`.

- **Komplett-Backup (D-01):** ein ZIP mit allen 8 Datenbanken (konsistente SQLite-Kopie), allen JSON-Dateien, Uploads, Beweisen, Transkripten und der Discord-Struktur, mit Prüfsummen-Manifest; Größenbudget sichtbar statt stillem Auslassen; ohne `.env`/`.session_secret`. Neu unter Verwaltung → Backups.
- **Sicheres Wiederherstellen (D-02):** Probelauf mit Vorschau, Bestätigung per Eingabe, Sicherheitskopie davor, alles wird vor dem Schreiben geprüft, bei Fehlern automatischer Rollback; `/ultimate/backup` überschreibt die laufende Datenbank nicht mehr per Dateitausch.
- **Kein Blockieren (D-03):** Backups laufen im Hintergrund-Thread, Discord-Daten werden im Event-Loop gelesen.
- **Aufbewahrung & Restore-Test (D-04):** Auto-Komplett-Backup im bestehenden Backup-Lauf, 7 täglich / 4 wöchentlich / 6 monatlich, wöchentlicher Restore-Test, Gesamtgrenze `PULSE_BACKUP_TOTAL_MAX_MB`.
- **Ein Datenbankpfad (D-05):** `PULSE_DB_PATH` gilt für alle Module.
- **Datenschutz (D-08):** Teamakte, Suche, Teamliste und `/ultimate` zeigen Warnungen nur der Person selbst und Verwarnungsberechtigten, Notizen nur Notizberechtigten und der Leitung (E-3); Datenschutzhinweis im Bewerbungsformular; neue Seite Verwaltung → Datenschutz mit Aufbewahrungsfristen (Standard aus) und Auskunfts-Export je Discord-ID.
- **Zeitstempel (D-09):** ein toleranter Parser für alle gespeicherten Formate; Bewerbungs-Erinnerungen rechnen wieder in Berliner Zeit.
- **Konsistenz-Diagnose (D-10) und Wachstumsüberwachung (D-07, Teil):** Systemstatus meldet verwaiste Schichten/Tickets/Voice-Fälle, unpassende Warnrollen, fehlerhafte Abmeldungen, übergroße Datendateien sowie letztes Backup und Restore-Test.
- **Neue optionale Einstellungen:** `PULSE_BACKUP_MAX_MB` (500), `PULSE_BACKUP_TOTAL_MAX_MB` (4000).

## Version 7.10.0 – Phase 1: Kritische Fehler & Sicherheit (Oktober 2026)

Details und Testnachweise: `docs/PHASE1_BERICHT.md`, Plan: `docs/VERBESSERUNGSPLAN.md`.

- **Bewerbungsportal (K-01):** Sitzung 3 h gleitend (höchstens 12 h nach dem Login), Entwurf wird im Browser gespeichert, Fehlerseiten und erneuter Login führen zurück zum ausgefüllten Formular.
- **RP-Verwaltung (K-02):** nur Admins, Leitung und freigegebene Rollen; kein Löschen fremder Nachrichten mehr, nur die eigene letzte Ankündigung; 60 s Abstand je Aktion; Uhrzeit wird geprüft; kein Ausweichen in den falschen Kanal.
- **Sicherheit (K-03, K-14, K-17):** Platzhalter- oder zu kurzes Session-Secret wird nicht genutzt; Dashboard- und Bewerbungs-Login sind getrennte Token-Typen; CSV-Exporte gegen Formel-Injection geschützt; `/docs`, `/redoc`, `/openapi.json` nicht mehr öffentlich.
- **Gleichzeitige Aktionen (K-04):** Warnungen, Rücknahmen, Schicht- und Activity-Check-Warnungen sowie Voice-Support-Übernahmen schreiben nur noch ihre eigenen Änderungen zurück.
- **Datendateien (K-05):** beschädigte JSON-Datei wird gesichert (`.corrupt-…`) statt mit Standardwerten überschrieben; Schreiben mit `fsync`.
- **Tickets (K-06):** ohne gespeichertes Transkript wird der Kanal nicht gelöscht (umbenannt und gesperrt); Anhänge bis 8 MB werden gesichert; Transkript zusätzlich im Ticket-Log-Kanal.
- **Buttons nach Neustart (K-07):** Fall-Buttons aus `/pulse-ticket` und Büro-Anfragen funktionieren nach Neustarts, auch auf alten Nachrichten.
- **Fehlermeldungen (K-08, K-09):** jeder Slash-Fehler wird beantwortet (Fehler-ID); Bestätigungsdialoge antworten sofort, führen genau eine Aktion aus, prüfen Rechte erneut und zeigen den Ablauf an.
- **Betrieb (K-10, K-12, K-13, K-15, K-16):** ffmpeg/libopus im Docker-Image und Audio-Diagnose; Moderations-Log-Kanal im Dashboard einstellbar; `discord.py>=2.6` und `tzdata`; Laufzeitdaten aus Git/Image ausgeschlossen; Routen-Snapshot-Test.
- **Neue Einstellungen:** Verwaltung → Discord-Auftritt → „Moderations-Log & RP-Panel“.

## Verifikation neuer Mitglieder und Datenreparatur (Oktober 2026)

- Neues Verifikationssystem (`cogs/verification.py`, `pulse_verification.py`): Unverifiziert-Rolle beim Beitritt, persistenter Button vergibt die Bürgerrolle (sichere Reihenfolge, idempotent, Rechte-/Hierarchieprüfung, Fehlerprotokoll). Konfiguration, Vorschau und Panel-Veröffentlichung unter Verwaltung → Discord-Auftritt. Standardmäßig aus.
- Einmalige, idempotente Reparatur von Dashboard-Abmeldungen mit vertauschten Spalten (`pulse_absence_repair.py`), mit Dateisicherung vor der ersten Änderung.
- Namenspräfix „Unverifiziert ✗“ stapelt nach der Verifikation nicht.

## Discord-Auftritt, Willkommen/Abschied und Verwaltungsbereich (Oktober 2026)

- Zentrales Embed-Designsystem (`pulse_embed_design.py`) mit semantischer, im Dashboard änderbarer Farbpalette; alle fest verdrahteten Embed-Farben in 19 Dateien umgestellt.
- Neues Willkommen-/Abschiedssystem (`cogs/welcome.py`, `pulse_welcome.py`): Profilbild oben rechts, eigenes Banner unten (Upload oder https-URL), Platzhalter mit Validierung, kontrollierte Erwähnung, Testnachricht.
- Neuer Verwaltungsbereich `/admin` mit Sidebar-Umschalter „Team | Verwaltung“; Discord-Auftritt unter `/admin/discord`. Bestehende URLs bleiben gültig.
- Schnellsuche zeigt Verwaltungslinks nur noch berechtigten Personen.
- Details: `docs/PULSE_DISCORD_DESIGN.md`.

## Version 7.8.27 – Alte Ankündigungen finden, erklären und wiederholen

- Neuer Slash-Command-Bereich /ankuendigung mit Admin-Einrichtung des ursprünglichen Ankündigungskanals.
- Alte Nachrichten und Embed-Inhalte lassen sich anhand von Stichwörtern durchsuchen; der Suchbereich ist zwischen 100 und 5.000 Nachrichten einstellbar.
- /ankuendigung erklaeren bereitet die wichtigsten Aussagen in einfacher Sprache auf, verlinkt das Original und ergänzt keine neuen Serverregeln.
- /ankuendigung wiederholen veröffentlicht den ausgewählten Originaltext mit vorhandenen Embeds/Anhängen erneut, markiert ihn sichtbar als Wiederholung und löst keine Erwähnungen aus.
- Die Funktionen brauchen keine zusätzliche KI-API und laden den Nachrichtenverlauf erst auf ausdrückliche Anfrage.
- Neue Utility- und Regressionstests decken die Suche nach Fahrzeugfarben, verständliche Aufbereitung und Markdown-Bereinigung ab.

## Version 7.8.23 – Übernehmen, Übertragen und Abschließen von Voice-Supportfällen

- Supportmeldungen enthalten nun dauerhafte Buttons zum Übernehmen, Übertragen und Beenden eines Falls.
- Übernehmen und Übertragen ist nur für die konfigurierte Support-/Bereitschaftsrolle möglich. Der Supporter muss bereits in einem normalen Sprachkanal sein; der Bürger wird dorthin verschoben.
- Für den Bürger werden temporär Anzeigen, Verbinden, Sprechen, Sprachaktivierung ohne Push-to-Talk und Streamen freigeschaltet. Beim Übertragen werden die Rechte im vorherigen Supportkanal zurückgesetzt.
- Beim Beenden wird der Bürger aus dem Sprachkanal entfernt und sein ursprünglicher individueller Berechtigungs-Overwrite wiederhergestellt. Verlässt der Bürger den Supportkanal selbst, wird der Fall automatisch geschlossen und die Rechte werden bereinigt.
- Das Abschlussprotokoll wird im Kanal 1531443370172485703 als Embed mit Case-ID, Erstellungszeit, Nutzer, Supporter, Dauer und Abschlussgrund veröffentlicht.
- Die Bereitschaftsnachricht wird im Verlauf wiedererkannt, aktualisiert und bei vorhandenen Duplikaten auf eine Nachricht reduziert.

## Version 7.8.22 – Konfigurierbarer Voice-Support mit Schicht-Bereitschaft

- Eigener Dashboard-Menüpunkt Sprach-Support mit separater Konfigurations- und Fallübersicht.
- Wenn ein Mitglied während der eingestellten Öffnungszeiten den Voice-Warteraum betritt, legt Pulse einen privaten Support-Sprachraum an und verschiebt das Mitglied hinein. Leere vom Bot erstellte Räume werden wieder entfernt.
- Unterstützt eigene, passende leere Prefix-Kanäle mit temporären Berechtigungen; die ursprünglichen Rechte werden beim Schließen wiederhergestellt.
- Konfigurierbare Wochentage/Zeiten, Support- und Bereitschaftsrollen, Benachrichtigungskanal, Kategorie, Kanal-Prefix, private Notiz-Threads, Öffnen/Schließen-Meldungen, Bewertungen und optionale Wartemusik-Datei.
- Die Bereitschaftsrolle wird mit dem bestehenden Pulse-Schichtsystem synchronisiert: Start/Fortsetzen vergibt sie, Pause/Ende entfernt sie. Der Status im Check-in-Kanal wird automatisch aus den realen laufenden Dashboard-Schichten aktualisiert.
- Regressionstests decken Öffnungszeiten und die Erkennung des aktiven Dienststatus ab.

## Version 7.8.21 – Zuverlässige Antworten in beiden KI-Chats

- Der öffentliche KI-Support und die Team-KI haben keine gemeinsame globale 2-Sekunden-/8-Sekunden-Sperre mehr; Anfragen werden pro Kanal und Nutzer begrenzt, sodass Aktivität in einem Chat den anderen nicht still blockiert.
- Während einer API-Pause oder bei fehlender Konfiguration zeigt Pulse eine begrenzte Statusmeldung statt Fragen kommentarlos zu ignorieren.
- Nachrichten, die während einer laufenden Anfrage eintreffen, warten auf die interaktive Anfrage-Sperre und bekommen nach einem zwischenzeitlichen API-Ausfall eine Statusmeldung.
- Vorübergehende HTTP-5xx-/Verbindungsfehler der KI-Moderation pausieren nur noch die Moderation und blockieren nicht automatisch beide interaktiven KI-Chats. Gemeinsame Pausen bleiben für geteilte Quotenlimits (429) und Zugangsdatenfehler (401/403) aktiv.
- Fehler im Support-Nachrichtenablauf werden protokolliert und führen – soweit Discord das Senden erlaubt – zu einem klaren Hinweis statt zu einem stillen Abbruch.

## Version 7.8.20 – Ticket-Panels reparieren sich automatisch

- Wenn eine gespeicherte Ticket-Panel-Nachricht gelöscht wurde, veröffentlicht Pulse beim nächsten Refresh automatisch eine Ersatznachricht im konfigurierten Kanal und speichert die neue Nachrichten-ID.
- Das gilt sowohl für das ältere Standard-Panel als auch für eigenständige Panels aus dem Panel-Builder. Berechtigungs- und API-Fehler werden weiterhin protokolliert, statt endlos neue Nachrichten zu erstellen.
- Die vorhandenen Korrekturen für Probezeit-Auswahl (3 oder 7 Tage), Warn-Gültigkeitsdauer und automatische Bereinigung abgelaufener Warnungen/Folgesanktionen bleiben erhalten.

## Version 7.8.19 – Warn-Sperren und Backups repariert

- Absturz bei der automatischen Entfernung abgelaufener Warn-Folgerollen behoben: Jede gespeicherte Folgerolle wird jetzt anhand ihrer eigenen Rollen-ID aufgelöst. Fehlerhafte Datensätze bleiben zur Prüfung erhalten, statt die komplette Bereinigung abzubrechen.
- Manuelle und automatische Server-Backups funktionieren wieder, wenn ein Server-Icon ausgelesen wurde; der zuvor falsche Variablenname hat den Erstellungsprozess mit NameError abgebrochen.
- Regressionstests sichern beide Korrekturen ab. Die aktuelle Namenspräfix-Synchronisierung hält Datei-I/O aus dem Discord-Event-Loop heraus, damit der Gateway-Heartbeat bei großen Mitgliedslisten nicht blockiert wird.

## Version 7.8.18 – Supportfälle zwischen Teammeetings

- Die Teamliste und jede Teamakte zeigen jetzt die Zahl der abgeschlossenen Pulse-Tickets pro Teammitglied seit dem letzten bestätigten Teammeeting-Zeitraum.
- Unter Teambesprechung kann die Teamleitung nach dem Meeting den bisherigen Zeitraum archivieren und eine neue Zählung starten.
- Die abgeschlossene Wochenzählung wird intern gespeichert; die aktuelle Periode ist startinklusive und endexklusiv, damit Tickets nicht in zwei Zeiträumen gezählt werden.
- Es werden echte, abgeschlossene Tickets gezählt, die bei Abschluss einem Teammitglied zugeordnet waren; offene oder nicht übernommene Tickets erhöhen den Wert nicht.

## Version 7.8.17 – Wiederherstellung mit robuster API-Kompatibilität
