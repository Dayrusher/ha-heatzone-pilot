# Changelog

## 0.3.0b6 — 01.12.2026

- Bewusste Änderungen des manuellen ST1820-Offsets oder Rückfalloffsets umgehen die 15-Minuten-Frist für automatische Displaykorrekturen. Auch Zurücksetzen auf 0 wird übertragen, statt zunächst nur in HeatZone Pilot zu wirken.
- Eine noch ausstehende Temperaturmeldung nach der vorherigen Korrektur wird weiterhin abgewartet, damit alte Messwerte nicht mit einem neuen Geräteoffset doppelt korrigiert werden.
- Automatische Referenzanpassungen bleiben begrenzt; bloßes Speichern oder Umbenennen löst keine zusätzliche Freigabe aus. Gerätebasis, Wertebereich und Rückleseprüfung bleiben erhalten.
- Regressionstests für −5 → +5 → 0, verzögerte Meldungen, Celsius/Fahrenheit, Rückfalloffset und den HA-Speicherbefehl. Hilfetext zur tatsächlich aktiven Gerätekorrektur berichtigt.

## 0.3.0b5 — 30.11.2026

- Persistente Rückstelltimer für Shelly-RPC-Ausgänge: NC `auto_off`, NO `auto_on`, passend zur Heizfreigabe. Der einmalige Schalt-Timer bleibt für bestätigte Erneuerungen erhalten.
- Software-Neustart am Gen4 mit Firmware 2.2.0 real geprüft: Der Auto-Timer beginnt erneut mit voller Frist und verhindert den beobachteten Zustand ohne jeden Timer. Die alte Restzeit wird nicht fortgeführt.
- ST1820-Basisoffset mit Firmware-kompatiblem KVS-Schlüssel ohne Punkte speichern. Vorhandene lesbare Altanker übernehmen, beschädigte Anker nicht überschreiben, Transportzugriff auf eigene Schlüssel begrenzen.
- Regressionstests für verlorene Neustart-Timer, NC/NO-Rückstellung, fehlende unnötige Konfigurationsschreibvorgänge und Offsetmigration. Hardwareprüfstand anschließend vollständig zurückgestellt; keine neue Integration in das persönliche HA installiert.

## 0.3.0b4 — 30.11.2026

- Fünf neue Raum-Entitäten: Störung, Ventil offen, geglättete Regeltemperatur, Regelabweichung und verbleibende Schaltsperre.
- Bestätigungsbasierte Öffnungsdauer und Öffnungszyklen im Echtbetrieb, mit dauerhaft gespeicherten Summen und ohne nachgerechnete Ausfallzeiten.
- Interaktive Verläufe mit Zeiträumen, Kalenderwoche/-monat, Vor-/Zurück, eigener Datumsauswahl und Wertebox für Maus, Touch und Tastatur.
- Bestehende HA-History-/Recorder-Anbindung lesen, Datenlücken erhalten und verspätete Antworten für inzwischen gewechselte Zonen verwerfen.
- Neue Entitäten und echte Recorder-Abfrage in getrenntem HA Core geprüft; [Anleitung](docs/ENTITIES-AND-HISTORY.md) ergänzt. Keine Änderung an einer persönlichen HA-Installation.

## 0.3.0b3 — 30.11.2026

- Sollwert vor dem Schreiben direkt am ST1820 lesen; bestätigten und angeforderten Wert getrennt anzeigen.
- Ausstehende Bestätigung mit zusätzlicher Sekundenprüfung verfolgen; Bestätigungsfrist beginnt mit der Anforderung.
- Schreibfehler sofort veröffentlichen. Ein unverändert alter Wandwert löscht einen Bestätigungsfehler nicht mehr.
- Native Climate-Attribute für angeforderte und fehlgeschlagene Solltemperatur; zusätzliche Geräte- und HA-Tests für Rückmeldung, Frist, Wiederverbindung und Timer-Abbau.
- [Bedienung und Konfliktverhalten](docs/SETPOINT-SYNC.md) dokumentiert. Keine Änderung an einer persönlichen HA-Installation und keine Hardwareabnahme.

## 0.3.0b2 — 30.11.2026

Modellbindung der Aktoren entfernt. Geeignete HA-Schaltentitäten werden über ihre vorhandene Integration geschaltet und erst nach Zustandsrückmeldung bestätigt. Shelly-RPC-Ausgänge, einschließlich Shelly 1 Gen4, behalten die lokale Freigabe und Rückleseprüfung; Mehrkanalgeräte verwenden den ausgewählten Ausgang. Leistungsmessung ist optional und wird bei mehreren Kanälen nicht versehentlich einem anderen Ausgang zugeordnet.

Ohne unterstützten Geräte-Timer werden keine Freigabe oder deren Ablauf erfunden. Einrichtung und Live-Monitor zeigen die fehlende lokale Abschaltung; die zugehörigen Timerfelder werden ausgeblendet. Konfigurationsschalter und eigene Integrationsschalter sind ausgeschlossen. Zusätzliche Prüfungen decken allgemeines HA-Schalten, NC/NO, verspätete/fehlende Rückmeldung, passive Sperre, Gen4-Erkennung und Kanalbindung ab.

## 0.3.0b1 — 30.11.2026

Erste öffentliche Testausgabe vorbereitet: HACS-Metadaten, echte GitHub-Verweise, lokales Brand-Icon, Fehlervorlagen und Installations-/Update-Anleitung. GitHub-Workflows prüfen Software, HACS und Hassfest und erstellen erst nach erfolgreichen Prüfungen eine Veröffentlichung oder einen Release-Entwurf. Versionsnummer, Tag und Repository werden vor dem Release auf Übereinstimmung geprüft.

Der eigenständige Browser-Test bündelt das originale Frontend mit einer JavaScript-Portierung der Simulationslogik. Sieben Vergleichsabläufe mit 331 Befehlsprüfpunkten gleichen die Ergebnisse mit dem Python-Simulator ab. Der Betreiber hat den Browser-Bedientest abgeschlossen; die orange Heizt-Markierung ist von 3 auf 6 Pixel verbreitert. Interne Arbeitsnotizen sind von Quellpaketen und Veröffentlichung ausgenommen.

Die reale Shelly-/Firmware-/Timer-/Display-Abnahme steht weiterhin aus. Zielstand ist HA Core 2026.11.3. Der Browsertest gilt nicht als Hardwareabnahme oder persönliche HA-Einrichtungsprüfung.

## 0.2.1 — 30.11.2026

Zonen verwenden die aktuelle, auf den Integrationseintrag begrenzte Gerätesuche von HA Core 2026.11.3. Der veraltete Aufruf konnte das Anlegen der ersten Zone im tatsächlich laufenden Core verhindern.

Beim HA-Stopp werden Zeitgeber und Zustandsabonnements abgemeldet, Einstellungen gespeichert und Benachrichtigungsaufgaben beendet. Bereits laufende Vorgänge werden vor dem Einsammeln der Aufgaben abgeschlossen, damit keine verspätet erzeugte Aufgabe das Entladen überlebt. Neue Befehle nach dem Stopp werden abgelehnt.

135 automatisierte Einzeltests bestanden. Zwei zusätzliche Systemabläufe starten echten HA Core in einer separaten lokalen Testkonfiguration und prüfen das installierte ZIP über HTTP, WebSocket und native Entitäten einschließlich Neustart, Umbenennen, Neuladen, Löschen und Shutdown. Shelly-Verbindung und Hardwareerkennung werden in diesen Systemtests nicht gestartet. Die erneute visuelle Browserprüfung ist durch die Windows-Browsersteuerung blockiert; Hardwareabnahme und Endkundentest bleiben offen.

## 0.2.0 — 30.11.2026

Aktive Regelung implementiert: zeitbegrenztes NC-/NO-Schalten, Rücklesen und Prüfen von Ausgang/Timer, bestätigte Sollwert-Synchronisation und ST1820-Geräteoffset mit begrenzten Schreibzugriffen. Der Verbindungsadapter nutzt die bestehende offizielle Shelly-Integration; keine eigene Gerätesitzung und keine zusätzlichen Benutzer-Automationen.

Kalibrierungsbasis wird vor dem Schreiben gesichert und im eigenen Geräteschlüssel verankert. Sensorbericht und Offsetkonfiguration werden bei verzögerter Meldung zeitlich zugeordnet. Eine fehlende Display-Metadatenabfrage entwertet keine gültige native ST1820-Temperatur. Fehlgeschlagene Schaltanforderungen bestätigen keinen Ausgang und keine Lease; Wiederholungen sind begrenzt und Störungszeiten bleiben erhalten.

Simulation bleibt die leere Vorauswahl, Monitoring passiv, Aktive Regelung eine eigene Betriebsart. Oberfläche, native Entitäten, Export und Dokumentation sind angepasst. 134 Tests bestanden, einschließlich 24 Protokoll-/Aktivtests mit unabhängiger RPC-Geräteemulation. Reale Hardwareabnahme steht aus; kein persönlicher Home Assistant wurde eingerichtet oder verändert.

## 0.1.2 — 30.11.2026

Sollwertgrenzen bleiben nach dem Anlegen, Ändern und Wiederherstellen einer virtuellen Zone erhalten. Simulierte Wand-Sollwerte beachten den Zonenbereich und die Schrittweite. Änderungen an der Konfiguration verwerfen eine noch ausstehende alte Sollwertanforderung.

Nach Steuerungspause, Sommerbetrieb oder ausgeschalteter Zone beginnt die Temperaturglättung mit einem frischen Messwert. Das Lease-Modell berücksichtigt bei einem späten Wiederanlauf den tatsächlichen Ablaufzeitpunkt; bereits abgelaufene Mindestschließzeiten beginnen nicht erneut. Der Ablaufstatus bleibt bei anhaltendem Aktorausfall sichtbar.

Gespeicherte Konfiguration wird vor Übernahme vollständig geprüft; Fehler verändern den bestehenden Zustand nicht teilweise. Neue Grenzfalltests und ein reproduzierbares siebentägiges Szenario mit sieben virtuellen Zonen ergänzen die Prüfung. Insgesamt 103 Tests bestanden. Reale Ausgänge bleiben gesperrt.

## 0.1.1 — 30.11.2026

Fehler beim gleichzeitigen Einlesen von ST1820-Temperatur und Aktorleistung behoben: Die Leistungseinheit überschreibt nicht mehr die Temperatureinheit. Dadurch bleiben gültige Wandtemperatur und Sollwert auch bei vorhandener oder ausgefallener Leistungsmessung verfügbar.

Zusätzliche Regressionstests für Celsius/Fahrenheit zusammen mit Watt/kW, ausgefallene Leistungssensoren, veraltete GUI-Befehle und Befehle nach dem Entladen. Versionskonsistenz zwischen Manifest, Laufzeit und Paketmetadaten geprüft. Reale Geräteschreibzugriffe bleiben gesperrt.

## 0.1.0 — 30.11.2026

Erste Software-Testversion mit leerem Einrichtungsassistenten, ausführbarer Simulation, passiver Shelly-Zuordnung, Temperaturkorrektur und ST1820-Rückfall, Regelung mit NC/NO und 60/30-Minuten-Mindestzeiten, 24h-Lease-Modell, Sollwert-Synchronisationsmodell, nativen Entitäten, grafischer Benachrichtigungsverwaltung und lokalem Simulator.

Reale Schaltausgänge, reales Sollwertschreiben und Offset-/Display-Synchronisation bleiben bis zu gesonderten Hardwaretests gesperrt. Kein Eingriff in die Installation des Benutzers.
