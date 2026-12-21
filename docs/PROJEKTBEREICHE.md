# Pulse – Projektbereiche

Diese Seite definiert die einheitlichen Bezeichnungen und Kurzbeschreibungen der wichtigsten Pulse-Bereiche. Sie dient als gemeinsame Grundlage für README, Issues, Pull Requests und technische Dokumentation.

## Produktbereiche

| Bereich | Einheitliche Beschreibung |
| --- | --- |
| **Discord-Bot & Serverintegration** | Verarbeitet Discord-Commands, Events, Interaktionen und serverbezogene Automatisierungen. |
| **Web-Dashboard & Zugriff** | Stellt die Verwaltungsoberfläche bereit und prüft Anmeldung sowie Berechtigungen serverseitig. |
| **Teamverwaltung & Personalprozesse** | Unterstützt Teamübersicht, Dienstzeiten, Schichten, Activity Checks, Abmeldungen, Personalakten und Rangabläufe. |
| **Recruiting & Bewerbungen** | Verwaltet Bewerbungen, Eignungstests, Gespräche und den dokumentierten Auswahlprozess. |
| **Tickets & Voice-Support** | Bündelt schriftliche Supportfälle, Zuständigkeiten, Transkripte und Voice-Support-Abläufe. |
| **Moderation & Serversicherheit** | Unterstützt konfigurierte Moderationsregeln, Schutzmechanismen und nachvollziehbare Sicherheitsprotokolle. |
| **Aufgaben & Zusammenarbeit** | Organisiert Aufgaben, Schulungen, Kalender, Team-News, Wiki und Benachrichtigungen. |
| **Automatisierung & Intelligence** | Stellt regelbasierte Assistenz, Workflows, Simulationen und Auswertungen bereit. |
| **Betrieb, Daten & Wiederherstellung** | Umfasst Systemdiagnose, Monitoring, lokale Persistenz, Backups, Restore und Deployment-Prozesse. |

## Sprach- und Dokumentationsregeln

- Verwende dieselben Bereichsnamen in Issues, Pull Requests, README und technischen Übersichten.
- Beschreibe Funktionen sachlich und nur so weit, wie sie im aktuellen Code vorhanden oder für den jeweiligen Server konfigurierbar sind.
- Unterscheide zwischen vorhandenen, optional aktivierbaren und geplanten Funktionen.
- Versprich keine Verfügbarkeit, Sicherheit oder Automatisierung, die nicht durch Code, Konfiguration und Tests gedeckt ist.
- Änderungen an einem Produktbereich sollen die betroffenen Module, Schnittstellen und Tests im Pull Request benennen.

## Verwendung

- **README:** kompakte Übersicht für Besucher und Nutzer.
- **Funktionskatalog:** ausführliche Funktions- und Ablaufbeschreibungen.
- **Issue-Formulare:** Auswahl des betroffenen Bereichs zur besseren Einordnung.
- **Pull Requests:** Dokumentation des betroffenen Bereichs und der Regressionstests.
