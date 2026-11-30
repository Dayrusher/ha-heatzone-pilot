# Architektur — 0.2.1

Ein HA-Eintrag verwaltet dynamische Zonen. Die Einrichtungsoberfläche beginnt leer. Simulation, Überwachung und aktive Regelung sind ausdrücklich getrennte Betriebsarten; gespeicherte Zonendaten können keine aktive Betriebsart einschalten. Eigene WebSocket-Verwaltungsbefehle erfordern serverseitig Administratorrechte und verwenden eine Revision gegen veraltete Formulare.

## Module und Datenfluss

| Modul | Aufgabe |
| --- | --- |
| core.py | Validierung, Temperaturwahl, NC/NO, Hysterese, Mindestzeiten, Lease-Modell |
| engine.py | Zonen, bestätigte Präferenzen, Kurven, Ereignisse, Persistenz und Meldungspolitik |
| synchronization.py | Sollwertanforderung und bestätigte Wandrückmeldung, keine Offline-Warteschlange |
| notifications.py | Bearbeitbare Regeln, Verzögerungen, Zonenumfang, Dubletten und Entwarnung |
| shelly_adapter.py | Native Gerätezuordnung und Messwerte aus der offiziellen Shelly-Integration |
| native_transport.py | Begrenzte Kompatibilitätsbrücke zur vorhandenen Shelly-RPC-Verbindung |
| hardware.py | Rücklesegeprüfter Gerätevertrag, Timer und Offsetbasis |
| active.py | Beobachten → Regelentscheidung → Gerätebefehl → bestätigtes Ergebnis |
| coordinator.py | HA-Zeitsteuerung, Zugriffssperre, Store, Meldungsversand und Zustandsabonnements |
| climate.py, sensor.py, switch.py | Native HA-Entitäten und Recorder-Anbindung |
| frontend/ | Gebündeltes Web Component, Assistent, Monitor, Kurven und Meldungseditor |

Im aktiven Pfad werden Geräteantworten zuerst eingelesen. Alle unabhängigen Zonen werden nebenläufig geprüft. Die Engine berechnet die Anforderung; die Protokollschicht führt nur erforderliche Schalt-/Verlängerungsbefehle aus. Bei fehlender Bestätigung wird der vorher bestätigte Ausgangs-/Lease-Zustand nicht optimistisch vorwärtsgeschrieben. Meldungen werden erst nach dem Ergebnis bewertet, damit wiederholte Fehler nicht zwischenzeitlich als behoben erscheinen. Fehlgeschlagene Öffnungsversuche werden begrenzt; Schließen bleibt möglich.

Geräte-I/O ist zeitlich begrenzt. Der Adapter verwendet weder eigene Hosts noch gespeicherte Shelly-Zugangsdaten. Er hängt hinsichtlich der HA-internen Laufzeitstruktur vom geprüften Core-Zielstand 2026.11.3 ab. Details und offizielle Quellen stehen in DEVICE-PROTOCOL.md.

## Temperatur und Kalibrierung

Manuelle und Rückfallkorrektur beziehen sich auf die vor dem ersten HZP-Offsetabgleich gesicherte Gerätebasis. Gültige externe Referenzen werden gemittelt. Bei vollständigem Referenzausfall wird ein gültiger ST1820 weiterverwendet; das ist eine Information. Erst ohne gültige Regeltemperatur wird die Heizfreigabe nicht erneuert.

Referenzen verwenden das Alter der letzten Meldung (last_reported), nicht das Alter der letzten Wertänderung. Für die native ST1820-Temperatur entscheidet die offizielle Integration über Verfügbarkeit. Reine Metadatenfehler des Displayabgleichs machen eine gültige native Temperatur nicht automatisch ungültig.

Der Geräteoffset wird aus der Basis beziehungsweise aus Referenzmittel und unkalibriertem Sensorwert bestimmt. Ein eigener kleiner KVS-Eintrag verankert die ursprüngliche Basis auch über erneute HA-Einrichtung hinweg. Zeitstempel für noch nicht aktualisierte Temperaturberichte verhindern, dass eine neue Offsetkonfiguration von einer alten korrigierten Messung abgezogen wird. Schreibhäufigkeit und Korrekturbereich sind begrenzt.

Bei Quellenwechsel und nach Unterbrechungen wird die Glättung mit einem frischen gültigen Wert neu begonnen. Glättung, Hysterese und 60/30 Minuten bleiben gemeinsam anhand späterer Messkurven abzustimmen.

## Ausfälle und Wiederanlauf

Sommerbetrieb und AUS umgehen normale Mindestzeiten. Ohne gültige Temperatur oder bestätigbare Aktorverbindung keine neue Heizfreigabe. Die zuletzt tatsächlich eingerichtete lokale Shelly-Zeitbegrenzung läuft unabhängig vom HA-Prozess ab. NC/NO bestimmen dabei den Relaiszustand; eine physische Positionsrückmeldung wird nicht verwendet.

Geöffnete Ausgänge, ausstehende Schreibbefehle, Sensormesswerte und monotone Lease-Fristen werden nicht restauriert. Konfiguration, bestätigte Benutzerpräferenzen und Kalibrierungsmetadaten werden vollständig geprüft übernommen. Nach Neustart werden Wand-Sollwert, tatsächlicher Ausgang und noch vorhandener Gerätestimer neu eingelesen. Ein gespeicherter Simulatorzustand ersetzt keine aktuelle Geräteantwort.

Der lokale Simulator verwendet dieselbe Fachlogik und dasselbe Frontend, aber keinen Gerätetransport. Zusätzlich prüfen unabhängige RPC-Gerätesimulatoren den vollständigen aktiven Ausführungspfad einschließlich ihrer eigenen Timer.

## Verlauf und Diagnose

Der kurze Panel-Verlauf liegt im begrenzten Arbeitsspeicher. Dauerhafte Aufzeichnung erfolgt über native Sensoren im vorhandenen Recorder, sofern dort nicht ausgeschlossen. Es werden keine globalen Recorder-Einstellungen verändert. Simulierte Öffnungsdauer und Zyklen werden außerhalb der Simulation nicht als echte Laufzeitmessung ausgegeben.

Bereinigte Diagnosen enthalten keine Zonennamen, Entity-IDs, Messwerte, IP-Adressen oder Zugangsdaten. Der ausdrücklich heruntergeladene Konfigurationsexport enthält eigene Zonen, Gerätezuordnungen und die nötigen Kalibrierungsmetadaten.

Reale Firmware-, Ausfall- und Displaytests bleiben eine separate Abnahme. Das verhindert keine weitere Implementierung; der aktive Code ist vorhanden und mit emulierten Geräteantworten prüfbar.

## Aktorabstraktion ab 0.3.0b2

actuator.py trennt Aktorrolle und Hersteller. ActuatorRouter delegiert echte Shelly-RPC-Relaisausgänge an ShellyProtocol und allgemeine HA-Schalter an native switch-Aktionen. Die Bestätigung erfolgt anhand der HA-Entität; ein Aktions-ACK allein genügt nicht. Bei Shelly werden Kanal, Ausgang und Timer zurückgelesen. Der ST1820-Pfad bleibt getrennt über ShellyProtocol angebunden.

Die Laufzeitfähigkeit local_timeout wird in die Fachlogik übernommen. Fehlt sie, werden weder ein lokales Ablaufdatum noch Verlängerungen erzeugt. Fehler werden weiterhin gemeldet; Meldungen mit Lease-Zeitbezug greifen nur bei tatsächlich unterstützter Freigabe. Die Benutzerentscheidung erlaubt diese Aktoren trotz fehlender Geräte-Abschaltung.
