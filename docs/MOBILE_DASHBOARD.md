# Mobiles Pulse-Dashboard

Pulse besitzt neben dem normalen Desktop-Dashboard einen eigenen mobilen Einstieg unter **/mobile**.

## Bereiche

- **Teamliste:** kompakte Mitgliederkarten mit Suche, Teamakten und – abhängig von Rang und Admin-Rechten – Rollenverwaltung. Beförderungen, Degradierungen und Team-Kicks bleiben in der vollständigen Teamverwaltung erreichbar.
- **Schichtzeiten:** aktive Dienste und Pausen im Team sowie Starten, Pausieren, Fortsetzen und Beenden der eigenen Schicht. Die vorhandene Schichtlogik und Speicherung werden gemeinsam genutzt.
- **Melonly:** direkter Zugriff auf die vorhandene Melonly-Seite einschließlich Spielerakten und vollständiger Historie, sofern das bestehende Berechtigungsprofil den Zugriff erlaubt.

## Sicherheit und Kompatibilität

Das mobile Dashboard verwendet dieselbe Pulse-Session und dieselbe serverseitige Dashboard-Autorisierung. Team- und Rollenlinks führen zu den bestehenden, geschützten Routen. Mobile Schichtaktionen verwenden dieselbe Schichtfunktion wie das Desktop-Dashboard und die Discord-Befehle; es wird kein zweites Schichtsystem angelegt.

Die Desktop-Startseite, ihre Routen, Navigation und Darstellung werden nicht ersetzt oder umgestaltet. Der mobile Einstieg ist ein separater Pfad und kann als eigener zweiter Link geteilt werden:

https://<deine-dashboard-domain>/mobile

Ersetze den Platzhalter durch die tatsächlich konfigurierte Dashboard-Domain.
