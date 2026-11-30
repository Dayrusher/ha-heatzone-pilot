# Hardwareprüfungen und verbleibende Abnahme

Stand 30.11.2026: Nach ausdrücklicher Freigabe wurde ein Shelly 1 Gen4 ohne angeschlossenen Stellantrieb kurz geprüft. Die nachstehenden Beobachtungen gelten nur für diesen Prüfstand. Ein bestandener Software- oder Kurztest ist keine vollständige Gerätefreigabe.

Aktive Regelung ist eine ausdrücklich wählbare Betriebsart, Simulation bleibt die Vorauswahl. Andere Geräte, vollständige Heizkreise und die nachstehend offenen Fälle benötigen weiterhin eine separate Abnahme.

## Beobachteter Prüfstand am 30.11.2026

- Benutzer bestätigt: Shelly 1 Gen4 schaltet; Solltemperatur zwischen ST1820 und HeatZone Pilot wird in beide Richtungen synchronisiert.
- Gen4 Firmware 2.2.0: Einmal-Timer mit 20 Sekunden schaltet selbstständig aus. Verlängern desselben eingeschalteten Zustands verschiebt die Frist; der Einschaltzähler bleibt unverändert. Schließen entfernt den Timer und öffnet später nicht wieder.
- Gefundener Fehler: Software-Neustart während `toggle_after` erhält den Relaiszustand, verliert aber den Timer, trotz `initial_state: off`. Das sagt nichts über Stromverlust aus.
- Lösung für 0.3.0b5 real geprüft: Persistentes `auto_off` mit 30 Sekunden startet nach Software-Neustart neu und schaltet den NC-Relaiszustand aus. Persistentes `auto_on` mit 20 Sekunden stellt die NO-Relaislogik selbstständig auf EIN zurück. Es erfolgten nach dem Neustart nur Leseabfragen bis zum Ablauf, keine HA-Schaltbefehle. NO wurde elektrisch als umgekehrte Relaislogik ohne Stellantrieb geprüft.
- Auch mit aktiviertem persistentem Timer: Erneuerung ohne zusätzlichen Einschaltvorgang und Schließen mit gelöschtem Einmal-Timer bestätigt. Dies ist keine elektrische Impulsmessung mit Oszilloskop.
- Der Gen4 akzeptiert `auto_off_delay: 86400` und liefert diesen Wert zurück. Der Auto-Timer blieb bei dieser Parameterprüfung deaktiviert; anschließend wurde der ursprüngliche Wert wiederhergestellt. Das bestätigt die Annahme der 24-Stunden-Einstellung, keinen vollständigen 24-Stunden-Lauf.
- Die volle Frist beginnt nach jedem Software-Neustart erneut. Die alte Restzeit bleibt nicht erhalten. Wiederholte Neustarts können die Frist erneut verlängern.
- ST1820 Firmware 2.1.0-xc: Gepunkteter KVS-Schlüssel wird mit Fehler -103 abgelehnt. Neuer Schlüssel ohne Punkte erfolgreich geschrieben und zurückgelesen. Der Testeintrag wurde anschließend wieder entfernt; Geräteoffset unverändert bei 0 °C. Kein vollständiger Offset-/Displaytest.
- Vorhandene Steuerungen wurden für die Timerprüfung temporär pausiert und anschließend wieder aktiviert. Gerätekonfiguration und Ausgang wurden auf den vorherigen Zustand zurückgestellt. Es wurde keine neue Integrationsversion installiert.

Nicht dadurch geprüft: voller 24-Stunden-Lauf, Netz-/Spannungsverlust, OTA-Neustart, mechanische Ventilstellung, komplette Displaykorrektur, Mehrkanalgeräte oder andere Firmware.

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

## Unterstützte Shelly-RPC-Ausgänge — pro Installation prüfen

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
