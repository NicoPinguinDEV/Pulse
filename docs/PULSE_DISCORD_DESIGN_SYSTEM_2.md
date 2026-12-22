# Pulse Discord Design System 2.0

**Projekt:** [Issue #353](https://github.com/NicoPinguinDEV/Pulse/issues/353)  
**Ausgangslage:** zentrale Farben und Modern-Layout bestehen bereits; diese Version vereinheitlicht zusätzlich Informationsarchitektur, Komponenten, Aktualisierung und Qualitätskontrolle.

## 1. Zielbild

Jede dauerhaft sichtbare Discord-Nachricht soll wie ein Modul derselben professionellen Team- und Verwaltungssoftware wirken. BOCHUM RP und Pulse müssen sofort wiedererkennbar sein. Die Karte darf dabei nicht dekorativer werden als die Information: Lesbarkeit, klare Prioritäten und zuverlässiges Verhalten haben Vorrang.

**Bevorzugte Darstellung:** Discord Components V2 über `pulse_discord_style.py` und `pulse_embed_design.py`.  
**Kompatibilität:** klassische Embeds bleiben unterstützt, insbesondere für bestehende Nachrichten, APIs und Discord-Flows, bei denen ein Container nicht sinnvoll ist.

## 2. Visuelle Sprache

### Markenrahmen
- Markenname: Pulse TeamOS.
- Organisationsbranding: `© BOCHUM RP | V1` (bzw. der im Discord-Auftritt konfigurierte Footer).
- Eine ruhige Grundgestaltung mit einer Pulse-Primärfarbe; keine zufällige Regenbogenpalette.
- Semantische Farben haben feste Bedeutungen und werden aus der konfigurierten Palette bezogen.

### Semantische Palette
| Bedeutung | Token | Verwendung |
|---|---|---|
| Information / Marke | `brand` | neutrale Hinweise, neue Informationen |
| Erfolg | `success` | abgeschlossen, bestätigt, online |
| Aufmerksamkeit | `warning` | ausstehend, bald fällig, eingeschränkt |
| Kritisch / Fehler | `danger` | fehlgeschlagen, abgelehnt, sicherheitskritisch |
| Protokoll / neutral | `neutral` | Audit, Verlauf, reine Dokumentation |
| Hervorhebung | `highlight` | Auszeichnung, besondere Kennzahl |

Farben transportieren Bedeutung, nicht bloß Abwechslung. Status muss zusätzlich als lesbarer Text erscheinen, nie nur über Farbe.

### Typografie und Informationshierarchie
1. **Kopf:** kurzer, eindeutiger Nachrichtentitel und optionaler Modul-/Kontextname.
2. **Kernaussage:** Ergebnis oder aktueller Zustand direkt am Anfang.
3. **Primärinformation:** wichtigste Kennzahl, Entscheidung oder nächste Aktion.
4. **Details:** logisch gruppierte Felder statt langer, unstrukturierter Textblöcke.
5. **Kontext:** Akteur, Ziel, Grund, Referenz oder Zeit nur dann, wenn relevant.
6. **Fuß:** konfigurierter BOCHUM-RP-/Pulse-Footer und Zeitstempel.

Kurze Labels, konsistente Schreibweisen, lesbare Zahlen und sparsame Emojis. Keine dekorativen Trenner, die nur Platz verbrauchen.

## 3. Wiederverwendbare Nachrichtenmuster

| Muster | Einsatz | Pflichtinhalt |
|---|---|---|
| Statuskarte | Monitoring, Dienste, Jobs, Panels | Zustand, letzter Check, primäre Kennzahl, nächste Aktualisierung |
| Ereigniskarte | Rollenänderung, Beförderung, Bewerbung, Teamaktion | Aktion, betroffene Person, ausführende Person, Zeitpunkt |
| Auditkarte | Moderation, Sicherheit, Logs | Ereignis, Akteur, Ziel, Grund/Referenz, Zeitpunkt |
| Kennzahlenkarte | Aktivität, Voice, Backups, Statistik | Hauptwert, Bezugsgröße, Zeitraum, Datenfrische |
| Vorgangskarte | Tickets, Bewerbungen, Supportfälle | ID, Status, Priorität, Zuständigkeit, nächste Aktion |
| Aktionspanel | Menüs, Ticket-/Dienst-Panel, Verifikation | kurze Anleitung, klar beschriftete Interaktion, Berechtigungsgrenze |
| Ankündigungskarte | Community, RP, Team-Mitteilungen | prägnanter Titel, Kernaussage, Kontext, optionaler Call-to-Action |

Die Muster beschreiben die Informationsstruktur. Sie dürfen pro Bereich passende Felder ergänzen, aber nicht die Bedeutung von bestehenden Statuswerten verändern.

## 4. Dynamische Anzeigen

Fortschritts-, Auslastungs- und Kapazitätsleisten sind nur dann zulässig, wenn Zähler und Bezugsgröße echte, gültige Zahlen sind.
- Unbekannter Nenner: keine Prozentzahl und keine erfundene Leiste.
- Fehlerhafte oder veraltete Daten: sichtbar als nicht aktuell kennzeichnen.
- Werte über dem Nenner: Anzeige auf 100 % begrenzen; Rohwert bei Bedarf zusätzlich kenntlich machen.
- Eine Leiste muss immer zusätzlich Prozent bzw. Zähler/Nenner als Text zeigen.
- Farbschwellen müssen fachlich sinnvoll sein und im jeweiligen Kontext dokumentiert werden.

### Zentrale Builder

`pulse_embed_design.py` stellt für neue und migrierte Nachrichten diese wiederverwendbaren Vorlagen bereit:
- `make_status_card()`: Status zuerst, danach primäre Kennzahlen und operative Details.
- `make_event_card()`: Ereignis mit Akteur, betroffenem Ziel und Begründung.
- `make_audit_card()`: nachvollziehbarer Audit-Eintrag mit Akteur, Ziel, Grund und Referenz.
- `make_metrics_card()`: Kennzahlen mit Zeitraum und ergänzendem Kontext.
- `progress_bar()`: segmentierte, farbabhängige Auslastungs-/Fortschrittsanzeige; unbekannte oder ungültige Bezugsgrößen erzeugen bewusst keine Leiste.

Alle Builder verwenden die konfigurierte semantische Farbpalette, den BOCHUM-RP-/Pulse-Footer und die gemeinsamen Discord-Limits. Für moderne Container werden ihre Embeds über `send_styled()` gerendert.
## 5. Verhalten und Kompatibilität

Bei jeder Migration bleiben unverändert:
- Command-Namen, Funktionsumfang und Geschäftslogik.
- Button-/Select-/Modal-Callbacks, `custom_id`-Werte und Persistenz.
- Rollen, Berechtigungen, Kanal-IDs, Zielkanäle und Mention-Verhalten.
- Datenbank-Schlüssel, JSON-/SQLite-Formate und bestehende Referenzen.
- Aktualisierungsintervalle, Retry-/Fehlerregeln und externe API-Aufrufe.

Neue Nachrichten nutzen `send_styled()`; bestehende Nachrichten werden mit `edit_styled()` im bisherigen Nachrichtenformat bearbeitet. Dauerhafte Panels/Statuskarten verwenden `upsert_styled()`, wenn ein Stilwechsel eine einmalige Ersetzung erfordert. Komponenten dürfen nicht ohne Prüfung von Callbacks aus ihrer View gelöst werden.

Kurze ephemere Antworten bleiben kurze Antworten. Plattformbezogene Posts dürfen ihre begründete Plattform-Wiedererkennung behalten. Ein vorhandener Sonderstil ist nur dann eine Ausnahme, wenn er dokumentiert und getestet ist.

## 6. Bestandsaufnahme und Werkzeuge

Das read-only Audit erfasst Python-Quellen und meldet:
- direkte `discord.Embed`-Erzeuger,
- zentrale Embed-/Spec-/Components-V2-Builder,
- `send_styled()`, `edit_styled()`, `upsert_styled()`,
- direkte `.send(..., embed=...)`- und `.edit(embed=...)`-Aufrufe.

Ausführen:
```powershell
python tools/discord_message_audit.py
python tools/discord_message_audit.py --json
```

Der Audit ist ein Inventar, kein automatischer Rewrite. Jeder Treffer muss einem Nachrichtenmuster und einer Migration oder einer begründeten Ausnahme zugeordnet werden. Die CI veröffentlicht die aktuellen Zählwerte in der Workflow-Zusammenfassung.

## 7. Geordnete Migrationswellen

| Welle | Bereich | Schwerpunkte |
|---|---|---|
| 0 | Fundament | Audit, Designregeln, Testmuster, CI-Inventar |
| 1 | Monitoring und Betriebsstatus | Notruf-Hamburg, Pulse-Status, Automatisierungen, Backups |
| 2 | Personal und Dienst | Teamaktionen, Rollen, Beförderungen, Abmeldung, Dienst, Aktivität |
| 3 | Bewerbungen und Tickets | Bewerberkarten, Ticket-Vorgänge, Panels und Statusaktualisierung |
| 4 | Moderation und Sicherheit | Warnungen, Fälle, Automod, Honeypot, Einsprüche, Sicherheitsereignisse |
| 5 | Voice und Logs | Voice-Support, Transkripte, Audit-Protokolle, Verlauf |
| 6 | Community und RP | Ankündigungen, Quiz, RP-Verwaltung, Social und sonstige Community-Funktionen |
| 7 | Abschluss | Restliche DMs/Statusmeldungen, dokumentierte Ausnahmen, erneutes Vollinventar |

Jede Welle wird in kleine PRs aufgeteilt. Die Reihenfolge darf angepasst werden, wenn ein Modul stark von einer anderen Komponente abhängt.

## 8. Qualitäts-Gate pro Migration

- Tests für Inhalt und semantischen Status.
- Tests für klassisches Embed und Components V2, sofern beide Pfade unterstützt werden.
- Tests für Bearbeitung der bestehenden Nachricht und ggf. einmalige Ersetzung.
- Tests für bestehende Views, Buttons, Selects, Modals und Custom IDs.
- Tests für `AllowedMentions` und sichere Darstellung von Nutzereingaben.
- Discord-Limits für Titel, Beschreibung, Felder und Gesamttext.
- Keine Änderung an IDs, Berechtigungen, Datenformaten oder Geschäftslogik.
- Beide verpflichtenden GitHub-CI-Workflows müssen vollständig erfolgreich sein.

## 9. Fortschritt

- [x] Übergreifendes Vorhaben in Issue #353 angelegt.
- [x] Read-only Audit-Werkzeug und Regressionstests ergänzt.
- [x] Audit wird in der CI-Workflow-Zusammenfassung veröffentlicht.
- [x] Gemeinsame Status-, Ereignis-, Audit- und Kennzahlen-Builder ergänzt.
- [x] Dienst-Panel als erste Pilotmigration auf Pulse-Branding und Components V2 umgestellt; vier persistente `custom_id`-Werte unverändert getestet.
- [x] Gepufferte Moderations-Logs nutzen für mehrere Einträge einen einheitlichen Batch-Helper: Components V2 zeigt jede Karte in ursprünglicher Reihenfolge in derselben Nachricht; Classic behält die Mehrfach-Embed-Nachricht. Über 4.000 Zeichen fällt der Helper sicher auf das bisherige Mehrfach-Embed-Format zurück. Zehn-Karten-Limit und AllowedMentions sind regressionsgetestet.
- [x] Dauerhafte Teamlisten-Nachrichten verwenden `send_styled()`/`edit_styled()`; gespeicherte Nachrichten-IDs, Signaturvergleich, Retry-After-Behandlung und Aktualisierungsreihenfolge bleiben bestehen.
- [x] Admin-Reparatur des persistenten Dienst-Panels verwendet `upsert_styled()`; bei Classic/Components-V2-Formatwechsel wird die ersetzte Nachrichten-ID erneut gespeichert.
- [x] Das öffentliche Flaggenquiz sendet seine Quiz-Karte über `send_styled()`; `quiz_hint`, `quiz_skip` und die globale persistente View-Registrierung bleiben unverändert.
- [x] Die persistente AutoMod-Verwarnungs-DM nutzt `send_styled()` und `AllowedMentions.none()`; Verwarnungsstufe, DM-Fehlerbehandlung und gespeicherter Fallverlauf bleiben unverändert.
- [ ] CI-Inventar auswerten und verbleibende Legacy-Aufrufe den Migrationswellen zuordnen.
- [ ] Migrationswellen 1–7 schrittweise umsetzen.
- [ ] Gesamtaudit wiederholen; verbleibende Ausnahmen dokumentieren.

**Produktionsregel:** Keine Änderungen am VPS im Rahmen der Design-Audit- oder Migrations-PRs, bevor der jeweilige PR gemergt und der geprüfte Main-Commit freigegeben ist.
