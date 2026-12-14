# Phasenbericht F8 – Vorlagenbibliothek in den Aufrufpfaden (#123)

Re-Audit: 14.12.2026. Der ursprüngliche F8-Stand wurde auf diesem Feature-Branch um die zentralen Moderations-, Welcome/Leave- und Discord-Ankündigungs-Verbraucher ergänzt.
Audit #123 ist auf diesem Feature-Branch vollständig umgesetzt: Ticketantworten, Ankündigungen (Dashboard und Discord), Bewerber-DMs, Moderationsgründe sowie Welcome-/Leave-Texte nutzen die zentrale versionierte Bibliothek. Die bestehenden Legacy-Speicher bleiben als Kompatibilitäts- und Rückfallpfade erhalten.

## 1. Bestandsaufnahme: tatsächliche Leser und Schreiber

| Vorlagenart | Speicher | Leser (Aufrufpfad) | Schreiber | Bibliothek nutzt |
|---|---|---|---|---|
| Ticket-Schnellantworten | Setting `ticket_quick_replies` (`pulse_ticket_extras`) | `/antwort` und Autocomplete (`cogs/ticket_tools.py`), Editor-Textfelder (`webserver.py` `/tickets/tools`) | `POST /tickets/tools/replies` (nur Admin) | **ja (F8)** |
| Bewerber-Nachrichten | Zentrale `message_templates` für aktive Versionen, Legacy-Setting als Fallback (`pulse_app_comms`) | `dm_applicant`, Gesprächs-/Erinnerungs-/Einstellungs-/Ablehnungs-Pfade in `webserver.py` | Bewerber-Editor synchronisiert beim Speichern/Wiederherstellen (`sync_library`); `/vorlagen` | **ja (neuer DM-Aufrufpfad)** |
| Moderationsgründe | Neue Versionen in `message_templates`; bestehende `MRT-*`-Tabellen bleiben lesbar (`pulse_mod_reason_templates`) | `cogs/mod_cases.py` (kombinierter Leser, `resolve_reason`, Auswahl mit `{user}`/`{aktion}`) | `/vorlagen`; alte MRT-Verwaltung bleibt für vorhandene IDs | **ja (TPL-Adapter; keine ID-Migration)** |
| Willkommen/Abschied | Neue Versionen in `message_templates`; `welcome_config` bleibt Editor/Fallback (`pulse_welcome`) | `cogs/welcome.py` (`apply_library_templates`, `build_member_message`) | `/admin/discord` synchronisiert beide Texte; `/vorlagen` verwaltet Versionen/Archiv | **ja (welcome/leave)** |
| Ankündigungen | Zentrale `message_templates` (`announcement`) | Ankündigungsformular und Discord `/teamannounce` | `/vorlagen` | **ja (Dashboard + Discord)** |

Ticket-Schnellantworten, Ankündigungsformular, `/teamannounce`, Bewerber-DMs, Moderationsgründe und Welcome-/Leave-Events lesen jetzt aus `message_templates`. Die alten Speicher bleiben erhalten und werden nicht migriert.

## 2. Umsetzung: Ticket-Schnellantworten

Keine zweite Verwaltung: Die Seite „Ticket-Werkzeuge“ bleibt die Bearbeitungsoberfläche und schreibt weiter den bisherigen Speicher.

* `pulse_ticket_replies.py` (Verbraucher): `offers()` / `resolve()` lesen aus der Bibliothek, `sync_from_legacy()` spiegelt jeden Speichervorgang als neue **Version**.
* `cogs/ticket_tools.py`: `/antwort` und Autocomplete nutzen `offers`/`resolve`; nach dem Senden wird ein Ereignis `ticket.quick_reply_sent`
  (Vorlagen-ID, Version, Quelle, Korrelation `ticket:<id>`) geschrieben, die verwendete Version ist damit nachvollziehbar.
* `webserver.py` (3 Zeilen): `POST /tickets/tools/replies` ruft nach dem Speichern `sync_from_legacy`; ein Bibliotheksfehler blockiert das Speichern nie.
* `pulse_templates.py`: neu `lookup()` (Leser inkl. Archiv, ohne Zeilenkappe), `sync_kind()` (Abgleich mit Versionen), Konstante `TAKEOVER_ID`.

Entscheidungen und Semantik

| Anforderung | Umsetzung |
|---|---|
| Rechte beibehalten | gleiche Regel wie zuvor (`can_manage_tickets` oder Admin = Policy `ticket.manage`); ohne Recht wird nichts angeboten. Keine Erweiterung. |
| Guild-Isolation | Bibliothek je Server; Vorlagen eines fremden Servers sind unsichtbar. Der alte Speicher ist global (ein Server) und bleibt es. |
| Archivierte nicht anbieten | Archivierte Bibliotheksvorlagen werden nicht angeboten **und** nicht aus dem alten Speicher wiederbelebt (sie überdecken die Altzeile). |
| Versionen nachvollziehbar | Antwort enthält Vorlagen-ID und Version; Ereignis im Ticketverlauf. |
| Bestehende Platzhalter-Semantik | Bisher gab es **keine** Platzhalter: Texte wurden wörtlich gesendet. Legacy-Texte werden unverändert wörtlich gesendet. Bibliothekstexte kennen `{user}` (Name des Ticket-Erstellers, nie eine Erwähnung), `{ticket}`, `{category}`, `{staff}`. |
| Mention-Schutz | `@everyone`/`@here`/Rollen-Pings werden im Text und in eingesetzten Werten neutralisiert; zusätzlich bleibt `AllowedMentions(roles=False, everyone=False)`. |
| Fehlende Vorlage | kontrollierte Meldung (`ticket_quick_reply_missing`), kein Ereignis. Nicht renderbar (z. B. zwischenzeitlich archiviert) zählt als fehlend. |
| Legacy-Fallback | Leere oder fehlerhafte Bibliothek: alter Speicher antwortet. Nicht überführte Altantworten werden weiter angeboten. Keine automatische Migration; die Bibliothek füllt sich beim Speichern der Seite oder durch `import_legacy`. |
| Ungültige Platzhalter | Beim Speichern nicht in die Bibliothek aufgenommen und gemeldet; eine ältere Bibliotheksversion dieses Titels wird archiviert (Marker `legacy-sync`), damit der neue Alt-Text nicht von einer veralteten Version überdeckt wird. |
| Konkurrierende Änderung | Version wird mit `expected_version` geprüft; Konflikt wird im Abgleich gemeldet, nichts wird überschrieben. |

Bekannte Einschränkungen

* Reihenfolge: Bibliothekstexte erscheinen je Bereich alphabetisch, der alte Speicher behielt die gespeicherte Zeilenreihenfolge. Die Obergrenze 25 (Discord-Autocomplete) gilt weiter.
* Zwei Wahrheiten bis zum Ende der Übergangszeit: Wird die Bibliothek ohne die Seite bearbeitet (es gibt dafür keine Oberfläche), überschreibt das nächste Speichern der Seite den Text mit einer neuen Version. Das ist nachvollziehbar, aber bewusst nicht verhindert.
* Der Editor zeigt weiterhin den alten Speicher; Versionen und Archiv sind über die Bibliothek lesbar, es gibt noch keine Anzeige.

## 3. Integrationsanalyse der weiteren Vorlagenarten (nicht umgesetzt)

### 3.1 Bewerber-Nachrichten – angebunden, mit Legacy-Fallback

* `pulse_app_comms.resolve_for_guild` liest pro Vorlagenschlüssel die aktive zentrale Bibliotheksversion. `dm_applicant`, Gesprächseinladungen, Zusagen/Absagen und Gesprächserinnerungen verwenden diesen Resolver.
* `POST /applications/templates` und das Wiederherstellen einer Legacy-Version rufen `sync_library` auf. Jede Änderung wird in der zentralen Bibliothek als neue Version gespiegelt; der alte Speicher bleibt als Rückfall verfügbar.
* Das Bewerber-Editorformular zeigt aktive zentrale Texte an. Die zentrale Verwaltungsseite `/vorlagen` bleibt ebenfalls nutzbar.
* Der Bewerber-Kommunikationsjournal-Eintrag enthält jetzt die zentrale Vorlagen-ID und Versionsnummer. Ein Bibliotheksfehler blockiert das Versenden nicht; dann wird die bisherige Legacy-Vorlage verwendet.
* Manuell archivierte zentrale Vorlagen fallen auf den eingebauten Standardtext zurück und werden nicht versehentlich aus dem Legacy-Speicher reaktiviert. Nur mit `TAKEOVER_ID` markierte Archive erlauben ausdrücklich den Legacy-Fallback.
* Die Bibliotheksleseoperation nutzt serverseitigen `application.manage`-Kontext; Schreibvorgänge bleiben an die bestehende Admin-Prüfung des Bewerber-Editors und die zentrale Policy gebunden. Keine ID-Migration oder Änderung bestehender Bewerbungsdatensätze.

### 3.2 Ankündigungen – Dashboard und Discord angebunden

* `/announcements` nutzt `pulse_templates_pages.announcement_picker`; der vorhandene Formular- und Veröffentlichungsweg bleibt gleich.
* `/teamannounce` besitzt zusätzlich eine optionale Vorlagenauswahl mit versionsgebundenem Autocomplete. Die aktuelle Vorlage wird mit `{server}`, `{name}` und `{datum}` gerendert und anschließend durch denselben Veröffentlichungs-, Lesebestätigungs- und Vorschaupfad wie freie Eingaben gesendet.
* Ohne Vorlagenrecht bleibt die freie Texteingabe verfügbar; fremde Guilds, archivierte Versionen und ungültige Auswahl-Tokens werden abgelehnt.

### 3.3 Moderationsgründe – zentraler Leser, alte MRT-IDs bleiben erhalten

* Die zentrale Art `moderation_reason` speichert neue, versionierte Vorlagen mit Aktion als Bereich (`warn`, `timeout`, `kick`, `ban`) und den Platzhaltern `{user}`/`{aktion}`.
* `pulse_mod_reason_templates.list_templates` kombiniert aktive MRT-Legacy-Einträge mit zentralen TPL-Einträgen. Der bestehende MRT-Verwaltungsdialog zeigt weiterhin nur MRT-Datensätze; die zentrale Versionen-/Archivverwaltung liegt in `/vorlagen`.
* `resolve_reason` erkennt beide Tokenfamilien. Alte `MRT-…`-IDs und gespeicherte Fallakten bleiben unverändert; neu ausgewählte zentrale Versionen speichern ihre `TPL-…`-ID und Versionsnummer zusätzlich zum gerenderten Grundtext. Die bisherigen `get_template`-/`list_versions`-Lesefunktionen akzeptieren auch `TPL-…`, damit Fallverlaufs- und Versionsansichten die neuen Referenzen auflösen können.
* Das bestehende doppelte Moderationsrecht (Pulse-Rolle plus Discord-Recht) bleibt vor Auswahl und Ausführung maßgeblich. Die zentrale Bibliothek ist für die Verwaltung weiterhin Administratoren vorbehalten; der Leseradapter wird erst nach der bestehenden Moderationsprüfung aufgerufen.
* Es gibt keine Migration, Änderung der Mod-Tabellen, Änderung alter Vorlagen-IDs oder Rechteausweitung.

### 3.4 Willkommen/Abschied – zentrale Versionen bei unverändertem Legacy-Editor

* Die zentrale Bibliothek hat die Arten `welcome` und `leave`, jeweils mit festem Bereich `title`/`message`; es gibt pro Guild und Bereich genau einen festen Metadatentitel. Die vorhandenen acht Platzhalter bleiben erhalten.
* `/admin/discord` ist weiterhin der bekannte Editor. Speichern synchronisiert Titel und Nachricht als neue zentrale Versionen; der Join-/Leave-Handler liest die aktive Bibliotheksversion vor dem bestehenden Embed-/Banner-Aufbau.
* Der alte `welcome_config`-Speicher bleibt unverändert erhalten. Bei einem Fehler in der Bibliothek fällt der Handler auf den Legacy-Text zurück. Ein manuell archivierter Bibliothekstext fällt auf den eingebauten Standard zurück und wird nicht still aus Legacy wiederbelebt; ein ausdrücklich durch `TAKEOVER_ID` markierter Alttext darf weiterlaufen.
* Die zentrale Versionen-/Archivoberfläche ist `/vorlagen`; Kanaleinstellungen, Bannerdateien, Ping-Optionen, Deduplizierung und Bot-Filter bleiben in der vorhandenen Admin-Seite.

## 4. Tests (`tests/test_ticket_reply_templates.py`, `tests/test_pulse_templates.py`)

Neue Tests: Bibliotheksvorlage mit Version und Platzhaltern; Moderationsgründe kombinieren MRT- und TPL-Versionen, rendern `{user}`/`{aktion}`, beachten Aktion und Archiv; alte MRT-IDs bleiben lesbar. Willkommen/Abschied prüfen Sync, Versionsfortschritt, Archive, Legacy-Takeover, Fallback und Join-/Leave-Handler. `/teamannounce` prüft Autocomplete, Token, Platzhalter und Übergabe an denselben Veröffentlichungsweg; Dashboard-Picker bleibt bestehen. Rechte, Guild-Isolation, Mention-Schutz, ungültige Platzhalter, Konflikte und Backup/Restore bleiben abgedeckt. Bestehende Tests wurden nicht abgeschwächt.
Fünf Mutationsproben (Archiv-Wiederbelebung, Rechteprüfung, Rendering, Überdeckung, Übernahme-Marker) schlagen jeweils an.

## 5. Konflikte mit anderen Worktrees

| Worktree | Überschneidung mit F8 |
|---|---|
| `Pulse-99` (#99) | `webserver.py` (anderer Bereich; F8 ändert 3 Zeilen in `/tickets/tools/replies`), `pulse_app_comms.py` (F8 nicht berührt). Bewerber-Anbindung wartet. |
| `Pulse-177-b4` | `webserver.py` (2 Zeilen), `pulse_db.py`; F8 ändert `pulse_db.py` nicht. |
| `Pulse-177-b5` | `cogs/pulse_pro.py`, `pulse_pro.py`, `pulse_command_help.py`; F8 berührt sie nicht. F8 ändert `cogs/ticket_tools.py`; b5 fasst es nicht an. |

## 6. Kriterien für „#123 Fertig“

1. Ticket-Schnellantworten: zentrale Versionen, Leser und Legacy-Synchronisierung umgesetzt.
2. Bewerber-Nachrichten: zentrale Versionen, Editor-Synchronisierung, Journalreferenz und Fallback umgesetzt.
3. Ankündigungen: Dashboard-Picker und optionale `/teamannounce`-Vorlagenauswahl mit Rendering und bestehender Vorschau umgesetzt.
4. Moderationsgründe: zentrale, aktionsgebundene Versionen mit MRT-Kompatibilitätsadapter umgesetzt; keine Legacy-ID-Migration.
5. Willkommen/Abschied: zentrale `welcome`-/`leave`-Versionen mit bestehendem Admin-Editor, Fallback und Archivverhalten umgesetzt.
6. Versionen/Archiv: `/vorlagen` verwaltet alle sechs Vorlagenarten; bestehende Editoren synchronisieren die unterstützten Legacy-Arten.
7. Tests sichern die alten und neuen Leser, Rechte, Guild-Isolation, Fallbacks und Versionen.

**Ergebnis auf diesem Feature-Branch:** #123 ist **Fertig**. Keine Legacy-Tabelle, Einstellung, gespeicherte Fallreferenz oder Produktionsdaten wurden migriert oder gelöscht.
