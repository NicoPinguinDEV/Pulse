# Mobiles Pulse-Dashboard

Pulse besitzt neben dem normalen Desktop-Dashboard einen eigenen mobilen Einstieg unter **/mobile**.

**Fester Einstieg für den Live-Server:**
https://39209-52526.pph-server.de/mobile

## Bereiche

- **Teamliste:** kompakte Mitgliederkarten mit Suche, Teamakten und – abhängig von Rang und Admin-Rechten – Rollenverwaltung. Beförderungen, Degradierungen und Team-Kicks bleiben in der vollständigen Teamverwaltung erreichbar.
- **Schichtzeiten:** aktive Dienste und Pausen im Team sowie Starten, Pausieren, Fortsetzen und Beenden der eigenen Schicht. Die vorhandene Schichtlogik und Speicherung werden gemeinsam genutzt.
- **Melonly:** direkter Zugriff auf die vorhandene Melonly-Seite einschließlich Spielerakten und vollständiger Historie, sofern das bestehende Berechtigungsprofil den Zugriff erlaubt.

## Als App installieren

Die mobile Oberfläche ist eine eigenständige Progressive Web App (PWA). Sie besitzt ein eigenes Manifest, ein eigenes App-Symbol und einen Service Worker mit dem begrenzten Geltungsbereich **/mobile**.

- **Android (Chrome/Edge):** „App installieren“ antippen und die Installation bestätigen. Falls der Browser keinen Installationsdialog anbietet, über das Browser-Menü „App installieren“ oder „Zum Startbildschirm hinzufügen“ wählen.
- **iPhone/iPad (Safari):** „Zum Home-Bildschirm“ antippen, anschließend im Teilen-Menü „Zum Home-Bildschirm“ auswählen.
- **Desktop-Browser:** über den Installationsknopf oder das Browser-Menü installieren, sofern der Browser die Installation unterstützt.

Die installierte App startet direkt unter /mobile. Die mobile Navigation ist auf Touch-Bedienung ausgelegt; wichtige Schaltflächen besitzen größere Tippflächen und berücksichtigen die Safe-Area von Geräten mit Displayausschnitt.

## Offline-Verhalten und Datenschutz

Der mobile Service Worker ist von der bestehenden Desktop-PWA getrennt. Er speichert ausschließlich eine neutrale Offline-Infoseite. **Angemeldete Dashboard-Seiten, Teamdaten, Melonly-Daten, Formulare und API-Antworten werden nicht offline zwischengespeichert.** Schichtaktionen und Verwaltungsfunktionen benötigen weiterhin eine aktive Verbindung und die bestehende Pulse-Anmeldung.

Die Mobile-Ansicht verwendet dieselbe Pulse-Session und dieselbe serverseitige Dashboard-Autorisierung. Es wird kein zweites Benutzer-, Rollen- oder Schichtsystem angelegt.

## Schutz der Standardversion

Die Desktop-Startseite, ihre Routen, Navigation, Darstellung und das bestehende PWA-Manifest (/manifest.webmanifest) sowie der vorhandene Service Worker (/sw.js) bleiben unverändert. Die mobile PWA verwendet ausschließlich:

- /mobile
- /mobile/manifest.webmanifest
- /mobile/sw.js
- /mobile/icon-192.png
- /mobile/icon-512.png
- /mobile/icon.svg

Das normale Dashboard bleibt weiterhin über /dashboard erreichbar und wird durch die mobile Installation nicht ersetzt.

## Push-Benachrichtigungen

Web-Push-Benachrichtigungen sind noch nicht aktiviert. Dafür müssen ein serverseitiger Push-Schlüssel (VAPID), ein sicherer Speicher für Geräte-Abonnements und eine ausdrückliche Nutzerfreigabe ergänzt werden. Die PWA-Installation funktioniert davon unabhängig.
