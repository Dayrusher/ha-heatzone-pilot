# Spätere Hardwareprüfungen — alle offen

Am 30.11.2026 wurden keine realen Shelly-Aktoren, ST1820, Stellantriebe oder das Home Assistant des Benutzers verändert. Die Shelly 1PM Gen3 stehen noch nicht zur Verfügung. Ein bestandener Softwaretest ist keine Gerätefreigabe.

Version 0.2.1 enthält den aktiven Steuerungs- und Geräteprotokollpfad. Die Entwicklung wurde ohne Hardware fortgesetzt; alle nachstehenden realen Prüfungen bleiben eine separate Abnahme. Aktive Regelung ist eine ausdrücklich wählbare Betriebsart, Simulation bleibt die Vorauswahl.

## ST1820

- Tatsächliche Modellkennung, Firmware, verfügbare Entitäten, Sollwertgrenzen und Schrittweite feststellen.
- Sollwert am Gerät ändern und Übernahme nach HA prüfen; anschließend in Gegenrichtung.
- Gleichzeitige Änderungen, verzögerte Rückmeldungen, Rundung und verlorene Bestätigungen prüfen.
- Verbindung trennen und wiederherstellen: Wandwert übernehmen, keine alten Offline-Schreibbefehle ausführen.
- Verhalten nach Gerätestart und HA-Neustart prüfen.
- Prüfen, ob der gemeldete Istwert den Geräte-Offset bereits enthält.
- Lokales Lesen und Schreiben des dokumentierten `temp_offset`, Wertebereich, Schrittweite, Persistenz, eventuellen Neustartbedarf und Displaywirkung feststellen.
- Automatische Korrektur nur so entwickeln, dass sie sich nicht selbst aufaddiert. Grenzen und Schreibhäufigkeit festlegen.
- Eigenes Wandthermostat-Heizsymbol kann vom tatsächlichen HZP-Aktorstatus abweichen, da sein internes Relais unbeschaltet bleibt.

## Shelly 1PM Gen3

- Exakte Firmware und Kanalzuordnung prüfen; ausschließen, dass ein anderer Kanal gewählt wurde.
- Zeitbegrenzten Schaltbefehl zunächst mit kurzer Testdauer prüfen, danach maximale 24-Stunden-Dauer testen.
- Timer mehrfach verlängern, ohne das Relais kurz aus- und einzuschalten; tatsächliche Timer-Rückmeldung prüfen.
- Nach letzter Freigabe HA und Netzwerk separat unterbrechen; lokale Abschaltung ohne weiteren HA-Befehl nachweisen.
- Sicheren Startzustand und Timerverhalten bei Spannungsverlust, Neustart und Firmware-Neustart prüfen.
- NC und NO separat behandeln. Für NO ist Schließen unter Spannung EIN; bei Stromausfall bleibt NO mechanisch geöffnet.
- Konkurrenz durch Shelly-Cloud, andere Automationen, physische Eingänge oder manuelle Schaltbefehle erkennen und behandeln. Ein anderer Schreiber darf keine Freigabe unbemerkt umgehen.
- Sommerbetrieb und ausgeschaltete Zonen müssen den tatsächlichen sicheren Ausgangszustand herstellen und bestätigen.

## End-to-End

- Ein realer Kreis, danach mehrere Zonen unabhängig testen.
- Alle Referenzen ausfallen lassen: Rückfall auf gültigen ST1820 plus eingestellten Rückfalloffset, Information und normale Freigabeverlängerung.
- Auch ST1820 ausfallen lassen: Temperatur-Alarm und keine weitere Freigabe.
- Echte Benachrichtigungsziele und Fehler bei deren Zustellung prüfen.
- Temperaturkurven über mehrere Tage beobachten, dann Hysterese, Glättung und die vereinbarten 60/30-Minuten-Startwerte beurteilen.
- Vaillant-Regelung bleibt unabhängig; HeatZone Pilot steuert sie nicht.

## Installationsdaten

Die im Chat gezeigten Antriebe sind 230 V AC, NC, 1 W, maximal 550 mA Einschaltstrom, 4 mm Stellweg. Diese Daten werden nicht im Programmcode als allgemeine Vorgabe festgeschrieben. Elektrische Auslegung und mechanische Ventilkompatibilität sind getrennt von diesem Softwaretest zu prüfen.

## Zusätzliche Aktoren ab 0.3.0b2

Shelly 1 Gen4 separat über die offizielle Shelly-Integration prüfen: richtiger Ausgang, Timerverlängerung ohne Relaisimpuls, NC/NO und bestätigter Ablauf. Bei Mehrkanalgeräten jeden verwendeten Ausgang getrennt prüfen. Bei allgemeinen HA-Schaltaktoren Zustandsrückmeldung, AUS/Sommerbetrieb und Verbindungsfehler prüfen. Ohne unterstützten Geräte-Timer muss der Hinweis sichtbar sein; es darf keine autonome Abschaltung als geprüft gelten. Leistungsmessung ist keine Voraussetzung.
