# Prüfprotokoll — HeatZone Pilot 0.3.0b6

Stand: 01.12.2026. Ergebnis: aktiver Steuerungs- und Geräteprotokollpfad mit emulierten Geräten geprüft; kurze reale Timer-/Neustarttests am Gen4 sowie KVS-Prüfung am ST1820 vom 30.11.2026 nach ausdrücklicher Freigabe. Die damaligen Teständerungen wurden zurückgesetzt. Die Offsetverzögerung am 01.12. wurde nur lesend bestätigt. Keine Installation dieser Version auf dem persönlichen Home Assistant und keine vollständige Hardwareabnahme.

## Automatisierte Prüfungen

Neu in 0.3.0b6: Vier zusätzliche Geräteprotokolltests prüfen wiederholte manuelle Änderungen −5 → +5 → 0 innerhalb weniger Sekunden, Abwarten alter Temperaturberichte ohne doppelte Korrektur, Celsius/Fahrenheit mit unveränderter ursprünglicher Basis und Rückfalloffsetänderungen ohne Aufheben der automatischen Begrenzung durch Umbenennen. Ein zusätzlicher HA-Manager-Test durchläuft denselben `save_zone`-Befehl wie die Bedienoberfläche mit emuliertem Gerät. Die Tests für den schnellen Wechsel scheiterten vor der Korrektur reproduzierbar an der 15-Minuten-Frist.

Neu in 0.3.0b5: Die Emulation bildet den beobachteten Software-Neustart mit erhaltenem Relaiszustand und verlorenem Einmal-Timer nach. Tests prüfen die selbstständige NC-/NO-Rückstellung durch einen neu beginnenden persistenten Timer, unveränderte Konfiguration ohne erneutes Schreiben, Änderung der Freigabedauer, Abbruch ohne späteres Wiederöffnen, Firmware-Ablehnung gepunkteter KVS-Schlüssel, Übernahme einer älteren Basis ohne Verwendung bereits korrigierter Werte und beschädigte Anker ohne Überschreiben. Der HA-Vertrag prüft zusätzlich zulässige eigene KVS-Schlüssel und ausschließlich lesenden Altzugriff; der Mehrkanaltest bestätigt die Timerkonfiguration am ausgewählten Kanal.

Neu in 0.3.0b4 geprüft: fünf zusätzliche native Entitäten, gültiger Referenzrückfall ohne Problemstatus, unbekannter Ventilzustand bei fehlender Rückmeldung, Temperaturdifferenz als HA-Delta, reale Zähler für NC/NO, fehlgeschlagene Befehle ohne Phantomzyklen und gespeicherte Summen ohne restaurierten Ausgang. Hinzu kommen Zeiträume, Kalendergrenzen, Datenlücken, Einheitenumrechnung, Kurvenreduktion, Wertebox und Schutz vor verspäteten Antworten einer zuvor gewählten Zone. Der echte Core-Systemtest verwendet jetzt zusätzlich History/Recorder mit eigener SQLite-Datei und prüft die authentifizierte komprimierte Verlaufsantwort. Die Browserprüfung des lokalen Simulators bestätigt Zeitraumwahl und sichtbare Wertebox.

| Prüfung | Umgebung | Ergebnis |
| --- | --- | --- |
| Fachlogik, Ausfall-/Grenzfälle, Simulator, Geräteprotokoll und Paketierung | Python 3.12.14, unittest | 133 bestanden |
| Isolierte HA-Adapter-Vertragstests | Python 3.14.2, HA Core 2026.11.3, unittest | 44 bestanden |
| Frontendmodell, Texte, aktive/passive Bedienrechte und Basis-Rendering | Node, node:test | 25 bestanden |
| Echter Core, installiertes ZIP, HTTP-/WebSocket-/Entitätslebenszyklus | Python 3.14.2, HA Core 2026.11.3, Windows, Loopback | Erstinstallation und separater Neustart bestanden |
| Python-Lint und Format | Ruff 0.17.6 | bestanden |
| JavaScript-/CSS-Format | Prettier 3.7.4 | bestanden |
| Python-Syntax | compileall | bestanden |

Insgesamt 202 Einzeltests und zwei zusätzliche Core-Systemabläufe bestanden. Der aktive Pfad ist kein bloßer deaktivierter Platzhalter mehr: derselbe ActiveRunner und derselbe ShellyProtocol werden vom HA-Manager verwendet und von den Tests über eine unabhängige RPC-Geräteemulation ausgeführt.

## Geprüfte Geräteabläufe

Seit 0.3.0b3: verzögerte Sollwert-Bestätigung ohne Echo, frischer Wandwert vor dem Schreiben, fehlende Bestätigung mit anhaltender Fehleranzeige, Übernahme abweichender Wandwerte und Abbruch ohne Nachholen nach Verbindungsverlust. Die HA-Tests prüfen beide Richtungen über dieselbe native Climate-Entität, die separat sichtbare Anforderung, den Fristbeginn bei altem regulärem Prüflauf, sofortige Fehlerveröffentlichung, Ereignisbündelung und Abbau des Zusatz-Timers. Eine weitere Prüfung verwendet den echten HA-Timer und bestätigt ohne regulären 30-Sekunden-Prüflauf.

41 der Python-Tests prüfen das Geräteprotokoll und aktive Ausführung. Die Emulation implementiert eigene Ausgangszustände, Timer, Gerätezeit, verzögerte Temperaturberichte, Wand-Sollwerte, Konfiguration und KVS. Sie importiert weder Controller noch Home Assistant.

- NC und NO: korrekter Relaiszustand, lokale Freigabe und selbstständiger modellierter Ablauf ohne weiteren Controlleraufruf.
- Verlängerung desselben Ausgangszustands ohne zusätzlichen Relaiswechsel; Schließen und bestätigtes Löschen eines Flip-back-Timers.
- Fehlender Timer, fehlerhafter Status, fehlende Uhrzeit und nicht bestätigte Start-/Eingangskonfiguration: keine bestätigte Öffnung. Bei fehlgeschlagener Öffnung wird soweit möglich ein Schließbefehl versucht.
- Wiederholte Fehler behalten ihre Störungsdauer. Begrenzte Wiederholungen verhindern ständiges Pulsen; keine falschen Entwarnungen.
- Ausfall einer Zone blockiert eine unabhängige gesunde Zone nicht.
- Sommerbetrieb schließt vor Ablauf der normalen Mindestöffnungszeit. Ein nicht erreichbarer Ausgang wird nicht fälschlich als erfolgreich geschlossen veröffentlicht; vor der ersten Rückmeldung ist sein Zustand unbekannt.
- Gültiger ST1820-Rückfall bleibt Information und verlängert die Freigabe. Ohne gültige Temperatur keine Verlängerung.
- Sollwerte nach Anforderung und Rückmeldung, neuere Wandänderung und keine vorgemerkte Offline-Anforderung.
- Geräteoffset relativ zur gespeicherten Basis, keine erneute Addition nach nächster Messung, HA-Neustart oder erneut angelegtem Eintrag.
- Vorhandener Geräteoffset wird beim Referenzabgleich herausgerechnet; Fahrenheit-Offsets verwenden eine Temperaturdifferenz.
- Noch alte Temperaturberichte nach bestätigter Offsetänderung werden nicht mit dem neuen Offset fehlinterpretiert.
- Displaykorrektur wird in Bereich und Häufigkeit begrenzt. Ein Metadatenfehler oder ein nicht darstellbarer Offset macht eine ansonsten gültige ST1820-/Referenztemperatur nicht automatisch ungültig.
- Simulation und Monitoring können durch restaurierte Zonendaten nicht in aktive Regelung wechseln.

## Home-Assistant-Vertragstests

Die 42 HA-Tests verwenden echte Klassen aus HA Core für Config-Flow, Entitäten, Store und WebSocket-Anbindung. Sie prüfen unter anderem Administratorpflicht, Validierung, Lebenszyklus, fehlerhaften Panelstart, Asset-Registrierung, passiven Modus und echte Store-Dateirundläufe ohne restaurierte offene Ausgänge oder Leases. Der zusätzliche Test beendet den Manager während eines laufenden Vorgangs und prüft, dass auch danach eingereihte Benachrichtigungsaufgaben zuverlässig beendet werden.

Neu geprüft sind außerdem: leere aktive Einrichtung ohne einen Geräteaufruf; Wiederverwendung der bestehenden offiziellen Shelly-Verbindung; Sperre von Schreibzugriffen im passiven Transport; Ablehnung fremder RPC-Methoden und nicht verfügbarer Entitäten. Ein HA-Manager-Vertragstest führt aktive Sollwertänderung und Sommerbetrieb gegen die RPC-Emulation aus.

Grenzen dieser isolierten Vertragstests: kein laufender HA-Server, keine echte Shelly-Geräteverbindung. Registrierung und externe I/O-Grenzen werden ersetzt. Unter Windows wird ausschließlich ein beim Import eines fremden HA-OAuth-Hilfsmoduls benötigter Bluetooth-Datentyp ersetzt; die Integration verwendet kein Bluetooth. Die native Transportbrücke bezieht sich auf die interne Shelly-Laufzeitstruktur von Core 2026.11.3.

## Zusätzlicher Systemtest mit echtem Core

`tests_system/run_ha_system.py` startet HA Core 2026.11.3 und das zugehörige Frontend 20261028.8 programmgesteuert unter Windows. Die Testinstanz hat einen eigenen Konfigurationsordner und bindet ausschließlich an Loopback. Die Integration wird aus dem Integrations-ZIP installiert; ihr tatsächlicher Importpfad wird geprüft. Es gibt keine Verbindung zum persönlichen HA oder zu Geräten.

- Erster Prozess: echte HTTP-Konfigurationsstrecke, leere Ersteinrichtung, Zone speichern, native Klimaentität erzeugen, virtuelle Heizanforderung, Sollwert per Klima-Service, veralteten WebSocket-Befehl ablehnen, Nichtadministrator ablehnen, gebündeltes Panel-Asset ausliefern und AUS setzen.
- Zweiter frischer Prozess: gespeicherten Eintrag automatisch laden, Sollwert und AUS wiederherstellen, keine alte Freigabe restaurieren, Zone umbenennen, den Integrationseintrag über HTTP neuladen, keine doppelten Klimaentitäten, Zone samt nativen Entitäten löschen.
- Beide Prozesse: Core beenden, Zeitgeber/Zustandsabonnements abmelden und weitere Befehle ablehnen. Unerwartete Hintergrundfehler lassen den Test scheitern; die absichtlich geprüfte Zugriffsverweigerung ist als erwarteter Fehler begrenzt ausgenommen.

Dabei wurde der veraltete Geräteverwaltungsaufruf gefunden und durch die auf den Integrationseintrag begrenzte aktuelle Suche ersetzt. Ein eigener HA-Stopp-Listener ergänzt den Entladepfad.

Grenzen: Shelly, Bluetooth und Hardwareerkennung werden im minimalen Core-Test ausdrücklich nicht gestartet und an der Abhängigkeitsgrenze ersetzt. Der Systemtest prüft den Simulationsmodus mit echten Core-Subsystemen, keinen vollständigen nativen Shelly-Stack. Unbeteiligte Standardintegrationen sind ausgelassen. Windows erfordert den beschriebenen Bluetooth-Importersatz; dies ist kein Test einer unterstützten produktiven Windows-HA-Installation. Die GitHub-Workflows führen diese Prüfungen zusätzlich unter Linux aus. Der tatsächliche Stand jedes Commits ist unter https://github.com/Dayrusher/ha-heatzone-pilot/actions sichtbar; lokale Ergebnisse ersetzen keinen erfolgreichen GitHub-Lauf.

## Mehrtägiger Test und Coverage

Der reproduzierbare Test `python tools/run_scenarios.py --output testlauf.json` verarbeitet sieben virtuelle Zonen über sieben simulierte Tage in Minutenschritten: 70.567 Zonenbewertungen, NC/NO, Referenz- und ST1820-Betrieb, veraltete Meldungen, Temperatur-/Aktorausfälle, 30 Stunden Steuerungspause, Sommerbetrieb, deaktivierte Zone und ein Neustart. Die geprüften Invarianten bestanden. Dieser lange Test betrifft die Fachlogik; er ist kein siebentägiger Hardwarelauf und kein validiertes thermisches Gebäudemodell.

Coverage 7.18.0 misst 93 % Anweisungsabdeckung über core.py, engine.py, notifications.py, synchronization.py, hardware.py, active.py und statistics.py zusammen (986 Anweisungen). Diese Zahl gilt ausschließlich für diese HA-unabhängigen Module. Die HA-Adapter und das Frontend sind darin nicht enthalten.

## Oberfläche

Der Projektbetreiber hat den eigenständigen Browser-Bedientest abgeschlossen und die Oberfläche einschließlich der 6-Pixel-Heizt-Markierung bestätigt. Das ist kein persönlicher HA-Einrichtungs- oder Hardwaretest.

Fünf zusätzliche Node-Tests prüfen die eigenständige Datei, den kompletten Assistenten mit DOM-Ersatz, Rückfall, Timer und sieben Vergleichsabläufe mit 331 Befehlsprüfpunkten gegen den Python-Simulator. Vier zusätzliche Python-Tests prüfen Release-Identität, Versionsänderung, Tag-/Repository-Verwechslung und die Grenze zwischen öffentlichen Dateien und internen Arbeitsnotizen.

Für die erste Oberfläche 0.1.0 wurden Assistent, Referenzrückfall, Heizanforderung, modellierter Lease-Ablauf und Meldungseditor sowie helles/dunkles Desktop-Farbschema im Browser geprüft. Die aktuelle Version wurde zusätzlich über Node-Vertragstests auf korrekte aktive/passive Bedienrechte, Kennzeichnung und übersetzte Meldungen geprüft. Die erneute visuelle Browserprüfung wurde von der Windows-Browsersteuerung mit „browser URL policy enforcement is not yet supported for the current Windows browser“ abgebrochen. Deshalb werden weder eine aktuelle vollständige Desktopprüfung noch ein mobiler Sichttest als bestanden behauptet. Die im Chat gezeigte Beispielansicht war eine Vorschau mit synthetischen Werten.

## Noch separat offen

Reale Beobachtungen und weiterhin offene Fälle stehen in [HARDWARE-TESTPLAN.md](HARDWARE-TESTPLAN.md). Bestanden sind kurze Timerabläufe, Erneuerung ohne zusätzlichen Einschaltvorgang, Cancel und Software-Neustart mit persistentem Timer für NC-/NO-Relaislogik am Gen4 2.2.0 sowie KVS-Lesen/Schreiben am ST1820 2.1.0-xc. Vollständige 24 Stunden, Spannungsverlust, OTA-Neustart, Verdrahtung, mechanische Ventilstellung, Displaykorrektur und Regelung eines realen Heizkreises bleiben offen. Der Benutzer hat Installation, Schalten und bidirektionale Sollwertsynchronisation bereits bestätigt. Die 60/30-Minuten-Versuchswerte, Hysterese und Glättung sind noch nicht anhand realer Heizkurven abgestimmt.

Diese offenen Geräteprüfungen beschreiben die Grenzen der Softwareprüfung. Sie wurden nicht als Grund verwendet, den aktiven Steuerungscode unvollständig zu lassen.

## Aktoren ohne Modellfilter

Acht weitere HA-Vertragstests prüfen Gen4-/herstellerunabhängige Auswahl, Ausschluss eigener und Konfigurationsschalter, bestätigtes NC-/NO-Schalten über HA-Aktionen mit verzögerter Rückmeldung, Fehler ohne Zustandsbestätigung, passive Schreibsperre, unbekannten Zustand, den ausgewählten Shelly-Kanal mit lokalem Timer und den vollständigen allgemeinen Runner ohne erfundene Freigabe sowie Erholung nach einer erst verspätet bestätigten HA-Schaltaktion. Ein zusätzlicher Fachlogiktest prüft fehlende lokale Abschaltung; ein Frontendtest prüft sichtbaren Hinweis und ausgeblendete Timerfelder. Die HA-Aktorschicht ist von der ausschließlich HA-unabhängigen Coverage-Messung ausgenommen. Keine echten Geräte wurden geschaltet.
