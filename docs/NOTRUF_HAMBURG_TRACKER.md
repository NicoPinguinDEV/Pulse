# Notruf-Hamburg Live-Dashboard

Pulse kann eine einzelne Discord-Nachricht mit dem Spielerstand eines Emergency-Hamburg-Privatservers verwalten.

## Einrichtung

Die folgenden Werte werden ausschließlich in der Runtime-Umgebung des VPS (z. B. in der dortigen `.env`) gesetzt. Keine privaten Server-IDs oder Join-Links in Git committen.

```dotenv
PULSE_EMH_PRIVATE_SERVER_ID=
PULSE_EMH_JOIN_URL=
PULSE_EMH_CHANNEL_ID=1474514929682747508
PULSE_EMH_SERVER_NAME=Bochum RP
# PULSE_EMH_OWNER_NAME=
# PULSE_EMH_SERVER_CODE=
# PULSE_EMH_RADIO_CODE=
# PULSE_EMH_BANNER_URL=
```

- `PULSE_EMH_PRIVATE_SERVER_ID`: die mit `server getid` ermittelte UUID.
- `PULSE_EMH_JOIN_URL`: optionaler Roblox-Beitrittslink. Bei einem Serverwechsel den Link des neuen Servers setzen oder den Wert leeren, bis der neue Link verfügbar ist.
- `PULSE_EMH_CHANNEL_ID`: Discord-Textkanal für die Dashboard-Nachricht.
- `PULSE_EMH_BANNER_URL`: optionale öffentliche HTTPS-Bild-URL für den Banner unter den Serverdaten.
- Die übrigen Werte sind Anzeige-Fallbacks; Name und Besitzer werden bei erfolgreichem Abruf aus der API übernommen.

Der Bot benötigt im Zielkanal die Berechtigungen „Kanal ansehen“, „Nachrichten senden“, „Links einbetten“ und „Nachrichten verwalten“ (zum Bearbeiten der eigenen Dashboard-Nachricht).


## Darstellung in Discord

Das Dashboard nutzt Pulse's zentrales Discord-Designsystem (`pulse_embed_design.py` und `pulse_discord_style.py`):
- Im Stil **Modern** zeigt die Components-V2-Karte den Servernamen mit Bot-Avatar und darunter Status, Spielerstand, Inhaber und Servercode. Der zehnstufige Balken zeigt die Auslastung in Grün, Gelb oder Rot mit Prozentwert und freien Plätzen. Die Warteschlange steht neben der Spielerzahl und zählt bei der Auslastung nicht mit.
- Im Stil **Classic** bleibt es ein gebrandetes Embed mit derselben Informationsstruktur.
- Die Akzentfarbe in **Modern** und der Footer folgen der Konfiguration unter **Verwaltung → Discord-Auftritt → Embed-Design**.
- Mit gültigem Roblox-Beitrittslink erscheint der Beitrittsbutton in beiden Darstellungsarten.
- Wenn der Administrator den Nachrichten-Stil ändert, ersetzt Pulse die bestehende Dashboard-Nachricht einmalig und speichert die neue Nachrichten-ID. Anschließend wird wieder dieselbe Nachricht aktualisiert.

## Datenquelle und Grenzen

Die Implementierung nutzt `https://api.emergency-hamburg.com/public/servers`. Das ist eine in Community-Projekten verwendete, nicht offiziell dokumentierte öffentliche Schnittstelle. Ein veröffentlichter Wrapper liefert die Serverliste als Array; seine zusätzliche getTop-Funktion begrenzt lediglich sortierte Top-Ergebnisse auf maximal 100. Eine feste Obergrenze für die vollständige /servers-Antwort ist aus diesem Wrapper allein nicht ableitbar. Pulse fragt deshalb konservativ nur alle 10 Minuten ab.

Emergency Hamburg dokumentiert, dass nur öffentlich gelistete private Server auf der öffentlichen Liste erscheinen. Die Liste kann außerdem von Spielerzahl und Plattform-/Altersgruppen abhängig sein. Deshalb gilt:

- Pulse sucht ausschließlich nach einer exakten `privateServerId`-Übereinstimmung.
- Wird der Server nicht zurückgegeben, zeigt Pulse „nicht in der öffentlichen Serverliste gefunden“ und setzt die Spielerzahl nicht auf null.
- Bei API-Fehlern bleibt der letzte erfolgreiche Stand für die konfigurierte Server-ID mit seinem Zeitstempel als veraltet erkennbar.
- Die Warteschlange stammt aus `queueLength`. Bei einem fehlenden oder ungültigen Wert steht dort „–“. Eine gemeldete leere Warteschlange erscheint als „0“.
- Die Anzeige „Online“ bedeutet nur, dass die öffentliche API den Server bei diesem Abruf geliefert hat.

Das Dashboard legt seine Discord-Nachrichten-ID und den letzten erfolgreichen Datenstand in `pulse.db` ab. Nach Neustarts wird dieselbe Nachricht weiterverwendet. Wird sie gelöscht, legt Pulse kontrolliert eine neue an.

## Datenschutz

Private Server-ID und Join-Link gehören in die Runtime-Konfiguration, nicht in Quellcode, GitHub-Issues oder Tests. Die Parser-Tests verwenden ausschließlich synthetische Beispieldaten.
