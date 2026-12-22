# Roblox-Teamnamensliste

## Discord-Kanal

Pulse veröffentlicht und verwaltet das Panel automatisch in Kanal `1518240203540529252`. Die Nachricht wird beim Bot-Start gesucht und aktualisiert; wenn sie fehlt, erstellt Pulse eine neue Nachricht. Die Panel-Nachrichten-ID und die Einträge liegen in einer eigenen Datenbank `roblox_team_roster.db` im konfigurierten Pulse-Datenverzeichnis.

## Eintragen und Bearbeiten

Teammitglieder klicken auf **Roblox-Namen eintragen** und geben in dem Modal ausschließlich ihren Roblox-Benutzernamen ein. Der Discord-Anzeigename und die aktuelle höchste konfigurierte Teamrolle werden automatisch aus Discord ermittelt. In der öffentlichen Liste wird ausschließlich der lesbare Discord-Anzeigename angezeigt – keine rohe Nutzer-ID und kein `<@...>`-Platzhalter.

Pro Server und Discord-Mitglied ist nur ein Datensatz möglich. Eine erneute Registrierung wird abgewiesen. Mit **Eigenen Eintrag bearbeiten** kann das Mitglied ausschließlich seinen eigenen Roblox-Benutzernamen ändern.

Der Name wird auf 3–20 Zeichen geprüft und darf nur Buchstaben, Zahlen sowie höchstens einen Unterstrich enthalten. Der Unterstrich darf nicht am Anfang oder Ende stehen. Pulse führt dabei keine Roblox-Konto-Abfrage durch und speichert keine Roblox-ID.

## IC-Rechte

Nach dem Eintragen kann jedes Mitglied über das Auswahlmenü seinen eigenen Status setzen:

- **Ich habe bereits IC-Rechte**
- **Ich benötige noch IC-Rechte**

Bis zur ersten Auswahl wird der Status als **Noch nicht angegeben** dargestellt. Die Auswahl kann später jederzeit geändert werden.

## Automatische Synchronisierung und Zugriff

- Nur aktuelle Mitglieder mit mindestens einer konfigurierten Teamrolle dürfen einen Eintrag anlegen oder bearbeiten. Administratorrechte allein reichen nicht aus; Bot-Konten sind ausgeschlossen.
- Die höchste Teamrolle und die Reihenfolge werden anhand der aktuellen Discord-Rollenhierarchie neu berechnet, auch wenn sich die Position mehrerer Rollen ändert. Rollen-Umbenennungen werden aktualisiert. Wird eine konfigurierte Teamrolle gelöscht, gleicht Pulse die Einträge mit den aktuellen Rollen ab und übernimmt die nächste passende Teamrolle oder entfernt den Eintrag, wenn keine mehr vorhanden ist.
- Verliert ein Mitglied seine letzte konfigurierte Teamrolle, wird der Eintrag entfernt.
- Beim Verlassen des Servers wird der Eintrag entfernt.
- Die Liste nutzt Seiten mit jeweils bis zu 20 Einträgen, damit Discord-Nachrichtenlimits nicht zum Abschneiden der Liste führen. Das Embed zeigt oben kompakte Kennzahlen für Mitglieder, vorhandene/benötigte IC-Rechte und noch offene Statusangaben. Jeder Eintrag wird mit Discord-Anzeigename, Teamrolle, Roblox-Name und IC-Status sauber getrennt dargestellt.
- Alle Daten werden getrennt von Abmeldungen, Melonly und den vorhandenen Roblox-Spielerakten gespeichert.

## Tests

`tests/test_roblox_team_roster.py` prüft Username-Validierung, Teamrollenauflösung, eindeutige Einträge, Bearbeitung, IC-Rechte-Status, Rollenmetadaten und serverbezogene Löschungen.
