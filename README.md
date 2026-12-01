# HeatZone Pilot

Home-Assistant-Custom-Integration für zonenweise Fußbodenheizungsregelung mit ST1820, geeigneten Home-Assistant-Schaltaktoren und optionalen externen Referenzsensoren. Shelly 1 Gen4 wird über die offizielle Shelly-Integration unterstützt.

**Öffentliche Testversion 0.3.0b4 · Zielstand Home Assistant Core 2026.11.3.**

Diese Ausgabe enthält den aktiven Steuerungspfad einschließlich Gerätebefehlen, Rückleseprüfung, lokalem Shelly-Timer und ST1820-Offsetabgleich. Entwickelt und geprüft wurde lokal mit simulierten Geräten, isolierten HA-Core-Klassen und echtem HA Core in einer separaten Testkonfiguration. Es wurde nichts auf dem persönlichen Home Assistant installiert, eingerichtet oder an echten Geräten getestet. Die erste persönliche Einrichtung führt der Benutzer selbst durch.

## Betriebsarten

| Betriebsart | Verhalten |
| --- | --- |
| Simulation (Vorauswahl) | Virtuelle Werte und Ausgänge; keine Gerätezugriffe und keine echten Push-Nachrichten |
| Überwachung | Vorhandene Geräte ausschließlich lesen |
| Aktive Regelung | Zugeordnete Ventile mit zeitbegrenzten Befehlen steuern, Sollwerte und ST1820-Anzeige abgleichen |

Jede Einrichtung beginnt mit null Zonen. Die Betriebsart ist Teil des Integrationseintrags; eine gesicherte Zonenkonfiguration kann sie nicht selbst aktivieren. Es gibt keine persönlichen Raum-, Geräte- oder Sollwertvorgaben.

## Enthalten

- Fünfschritt-Assistent, dynamische Zonen und Gruppen, DE/EN und Home-Assistant-Farbschema.
- NC und NO pro Zone. Ventilzustand wird wie vereinbart aus Relais und Polarität abgeleitet; keine physische Positionsüberwachung.
- Manuelle Temperaturkorrektur oder Mittelwert gültiger Referenzsensoren. Bei Referenzausfall gültiger ST1820 mit optionalem Rückfalloffset; Information statt Temperatur-Alarm.
- Hysterese, einstellbare Glättung sowie 60/30 Minuten als unverbindliche Start-/Versuchswerte. Sommerbetrieb und AUS schließen ohne die normalen Mindestzeiten.
- Bei unterstützten Shelly-RPC-Ausgängen lokale, standardmäßig 24 Stunden begrenzte Heizfreigabe, standardmäßig alle fünf Minuten nach erfolgreicher gültiger Regelung erneuert. Kein eigenständiger Frostschutz- oder Ersatzregler.
- [Sollwert-Synchronisation in beide Richtungen](docs/SETPOINT-SYNC.md), mit frischer Rückleseprüfung, separat sichtbarer Anforderung und Übernahme neuer Wandwerte. Offline-Aufträge werden nicht nachgeholt.
- Geräteoffset mit gespeicherter Basis, begrenzter Schreibhäufigkeit und Rückleseprüfung. Korrekturen addieren sich nach Neustart oder erneuter Einrichtung nicht erneut auf.
- Live-Monitor mit Geräte-/Timerbestätigung und Offsetstatus, interaktive HA-Recorder-Verläufe, native Climate-/Sensor-/Binärsensor-/Sommer-Entitäten, grafische Meldungsregeln, Diagnose- und Konfigurationsexport. [Entitäten, Zähler und Diagrammbedienung](docs/ENTITIES-AND-HISTORY.md).

## Software-Abhängigkeiten

Benötigt werden diese Integration, die offizielle Shelly-Integration für den ST1820 und die bereits vorhandene Integration des gewählten Schaltaktors. Keine selbst anzulegenden Helfer, Automationen, MQTT-Broker, Node-RED oder Generic Thermostat.

Schaltaktoren werden anhand ihrer HA-Entität und Funktionen ausgewählt, ohne Modell-Whitelist. Allgemeine Aktoren verwenden die vorhandenen HA-Schaltaktionen. Die Leistungsmessung ist optional. Bei Shelly-RPC-Ausgängen, einschließlich Shelly 1 Gen4, verwendet die Integration zusätzlich den lokalen Geräte-Timer. Geräteverbindungen und Zugangsdaten bleiben bei den vorhandenen Integrationen. HA bietet für die benötigte atomare Kombination von Relaiszustand und Timer keine allgemeine öffentliche Shelly-Aktion. Deshalb kapselt `native_transport.py` den Zugriff auf die vorhandene `ShellyEntryData.rpc.device.call_rpc`-Verbindung. Dieser kleine Adapter ist für HA Core 2026.11.3 entwickelt und isoliert geprüft; er ist keine versionsunabhängige öffentliche HA-Erweiterungsschnittstelle. Andere Core-Versionen benötigen eine entsprechende Kompatibilitätsprüfung. Eigene Gerätesitzungen, IP-Adressen oder Zugangsdaten werden nicht angelegt.

## Schaltaktoren und Abschaltung bei HA-Ausfall

| Aktor-Anbindung | Schalten | Abschaltung unabhängig von HA |
| --- | --- | --- |
| Unterstützter Shelly-RPC-Ausgang, z. B. Shelly 1 Gen4 über die offizielle Shelly-Integration | Bestätigte RPC-Befehle mit dem gewählten Kanal | Lokaler Timer wird eingerichtet und geprüft |
| Geeignete normale HA-`switch`-Entität, z. B. Zigbee-, Matter- oder andere Relais | Native HA-Schaltaktion mit anschließender Zustandsbestätigung | Keine Geräte-Abschaltung durch HeatZone Pilot eingerichtet |

Ohne unterstützten lokalen Timer kann der letzte Schaltzustand bei HA-/Verbindungsausfall bestehen bleiben. Einrichtung und Live-Monitor weisen das aus. Zeitbegrenzungs- und Erneuerungsfelder werden nur für unterstützte Aktoren angeboten. Es wird keine nicht vorhandene Gerätefreigabe als bestätigt oder abgelaufen ausgegeben. Auch ohne Timer gelten Hysterese, Mindestzeiten, NC/NO, Sommerbetrieb und AUS während laufender, erreichbarer Steuerung.

Konfigurationsschalter und eigene HeatZone-Pilot-Schalter werden ausgeschlossen. Ein in einem anderen Integrationsweg eingebundener Shelly (z. B. Matter) wird wie ein allgemeiner HA-Schalter behandelt; die Shelly-RPC-Zeitbegrenzung benötigt die offizielle Shelly-Anbindung.

## Was aktive Regelung am zugeordneten Gerät konfiguriert

Bei unterstützten Shelly-RPC-Ausgängen werden Eingang `detached` und ein zur Ventilpolarität passender geschlossener Startzustand gewählt (NC AUS, NO EIN). Zusätzlich wird ein dauerhafter Rückstelltimer mit der konfigurierten Heizfreigabedauer eingerichtet: NC `auto_off`, NO `auto_on`; der jeweils andere Auto-Timer wird deaktiviert. Konfiguration und aktive Freigabe werden zurückgelesen. Gleiche Konfiguration wird nicht bei jeder Prüfung erneut geschrieben. Andere Schutzschwellen, Netzwerkeinstellungen und die Vaillant-Regelung werden nicht verändert. Ein erforderlicher Geräteneustart wird gemeldet; die Integration startet das Gerät nicht selbst neu.

Bei diesen Shelly-Ausgängen verwenden Öffnen und Verlängern denselben Relaiszustand mit `toggle_after`. Die Rückmeldung muss den gewünschten Ausgang und eine passende verbleibende Freigabe zeigen. Ohne bestätigten Timer wird keine neue Freigabe angezeigt; soweit die Verbindung noch funktioniert, wird ein Schließbefehl versucht. Normales Schließen löscht den Flip-back-Timer und prüft das Ergebnis, damit er später nicht versehentlich wieder öffnet. Nach fehlgeschlagenen Öffnungsbefehlen werden weitere Versuche begrenzt; Schließanforderungen bleiben möglich.

Ein Software-Neustart des Shelly 1 Gen4 (Firmware 2.2.0) kann den Relaiszustand erhalten und den einmaligen `toggle_after`-Timer verlieren. Der dauerhafte Timer beginnt nach diesem Neustart erneut mit der vollen Freigabedauer und stellt den Ausgang auch ohne HA wieder zurück. Das ist keine Fortsetzung der alten Restlaufzeit: Jeder weitere Geräteneustart kann die Frist erneut beginnen lassen. Kurztests mit NC-/NO-Relaislogik und ohne angeschlossenen Stellantrieb sind bestanden; ein voller 24-Stunden-Lauf, Stromverlust und andere Geräte/Firmware bleiben separat zu prüfen.

Der ST1820-Basisoffset wird vor der ersten Korrektur in einem eigenen kleinen KVS-Eintrag `heatzone_pilot_offset_base_v1` verankert und im HA-Store gesichert. Aktuelle Shelly-Firmware akzeptiert keine Punkte in KVS-Schlüsseln. Ein vorhandener lesbarer alter Schlüssel `heatzone_pilot.offset_base.v1` wird ohne Änderung seiner Basis übernommen und bleibt erhalten. Der Geräteeintrag bleibt bei Entfernen des HA-Eintrags erhalten, damit die bereits angewandte Korrektur beim erneuten Einrichten nicht zur neuen Basis wird. Andere KVS-Einträge werden nicht gelesen oder verändert. Ein beschädigter oder nicht lesbarer Anker wird nicht überschrieben; der Displayabgleich bleibt dann ausgesetzt. Automatische Korrekturen erfolgen höchstens alle 15 Minuten mit 0,1-Grad-Schwelle. Bewusst geänderte manuelle bzw. Rückfalloffsets umgehen diese Frist seit 0.3.0b6; eine neue Temperaturmeldung nach der vorherigen Korrektur wird weiterhin abgewartet. 0 bedeutet Rückkehr zur gespeicherten Basis. Die Software begrenzt Geräteoffsets auf ±5 °C. Eine darüber hinausgehende gültige Regeltemperatur bleibt trotzdem gültig, auch wenn die Anzeige nicht vollständig abgeglichen werden kann.

Fehlen nur die Metadaten für den Displayabgleich, bleibt eine laut offizieller Shelly-Integration gültige ST1820-Temperatur nutzbar. Sie wird dann unverändert verwendet und der zusätzliche Abgleich als ausgesetzt angezeigt. Das allein ist kein Temperaturausfall.

## Browser-Test ohne Installation

Die separat ausgelieferte Datei **HeatZone-Pilot-Browsertest.html** herunterladen und per Doppelklick im Browser öffnen. Sie benötigt weder Python noch Home Assistant, Server, Internetzugriff oder zusätzliche Software. Mit „Zone hinzufügen“ beginnt der leere Assistent. Alle Werte und Ausgänge sind virtuell; beim Neuladen beginnt der Test wieder leer. Die Konfiguration kann lokal heruntergeladen werden.

Die Datei bündelt das tatsächliche Integrations-Frontend mit einer JavaScript-Portierung der Simulationslogik. Sie ist ein Bedien- und Simulationstest, keine Installation der eigentlichen HA-Integration. Automatisierte Vergleichstests prüfen die Browserergebnisse gegen den Python-Simulator. Die Datei verbindet sich nicht mit HA oder Geräten; ihr CSP sperrt Netzwerkverbindungen.

Für Entwickler: `python tools/build_browser_demo.py --output Browser-Test.html` erzeugt die eigenständige Datei. `python tools/browser_fixtures.py --output build/browser-fixtures.json` erzeugt die Vergleichsfälle; `HZP_BROWSER_FIXTURES` und `HZP_BROWSER_HTML` geben deren Pfade für `node --test tests/browser.test.js` vor. Für Benutzer ist keiner dieser Befehle erforderlich.

## Lokaler Server für Entwickler

Quellcode entpacken und mit Python ab 3.12 ausführen:

```sh
python tools/simulator.py
```

Im Browser http://127.0.0.1:7084 öffnen und selbst die erste virtuelle Zone anlegen. Der Server ist ausschließlich an Loopback gebunden; Strg+C beendet ihn. Beim Start ist er leer, Daten werden nur im Arbeitsspeicher gehalten. Die Simulation enthält kein physikalisches Heizungsmodell.

## Installation und Updates über HACS

1. HACS in Home Assistant öffnen und **Benutzerdefinierte Repositories** auswählen.
2. `https://github.com/Dayrusher/ha-heatzone-pilot` hinzufügen; Kategorie **Integration**.
3. Für die erste öffentliche Beta die Anzeige von Vorabversionen aktivieren und **HeatZone Pilot** herunterladen.
4. Home Assistant neu starten.
5. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen → HeatZone Pilot** beginnen. Zum ersten Ausprobieren **Simulation** wählen.

Für Installation und Updates ist kein Python auf dem PC erforderlich. HACS verwaltet die Dateien; die offizielle Shelly-Integration stellt die vorhandenen Geräte bereit. Eigene Helfer oder Automationen sind nicht erforderlich.

Neue veröffentlichte Versionen werden über HACS angeboten. Vor dem Update die Versionshinweise lesen und eine HA-Sicherung erstellen. Update installieren und Home Assistant neu starten. Zum Aktualisieren den vorhandenen HeatZone-Pilot-Eintrag **nicht entfernen**: Zonen und Einstellungen liegen getrennt von den Programmdateien im HA-Store. Das Entfernen des Integrationseintrags löscht dagegen dessen gespeicherte Konfiguration.

Die Beta wurde mit HA Core **2026.11.3** geprüft. Eine höhere Core-Version ist durch die Mindestversion in HACS nicht automatisch als kompatibel bestätigt. Details zur Shelly-Schnittstelle und den offenen Hardwaretests stehen unten und im Prüfbericht.

## Manuelle Installation in Home Assistant

1. Den Ordner `custom_components/heatzone_pilot` aus dem Integrations-ZIP in den eigenen HA-Konfigurationsordner kopieren.
2. Home Assistant neu starten.
3. Unter Einstellungen → Geräte & Dienste → Integration hinzufügen nach **HeatZone Pilot** suchen.
4. Für den ersten Endkundentest **Simulation** wählen. Eine aktive Einrichtung später ausdrücklich als **Aktive Regelung** anlegen.
5. Den leeren Einrichtungsassistenten selbst durchlaufen. Siehe `docs/ENDKUNDENTEST.md`.

Der Code für aktive Steuerung ist implementiert. Kurze reale Timer- und Software-Neustarttests am Shelly 1 Gen4 sowie KVS-Lesen/Schreiben am ST1820 sind separat dokumentiert. Vollständige 24-Stunden-, Spannungsverlust-, Display- und Heizkreistests stehen aus; diese Softwareprüfung ist keine produktive Hardwareabnahme.

## Reproduzierbare Prüfungen

```sh
python tools/prepare_metadata.py
python -m unittest discover -s tests -v
node --test tests/frontend.test.js
python tools/run_scenarios.py --output testlauf.json
python -m compileall -q custom_components tools tests tests_ha tests_system
ruff check .
ruff format --check .
```

Die zusätzlichen isolierten HA-Vertragstests laufen mit Python 3.14.2 und HA Core 2026.11.3: `python -m unittest discover -s tests_ha -v`. Sie verwenden einen eigenen temporären Konfigurationsordner und keine Geräte. `coverage run -m unittest discover -s tests` und `coverage report` beziehen sich ausschließlich auf HA-unabhängige Fach-, Protokoll- und Orchestrierungsmodule.

Zwei weitere Systemabläufe starten echten Core mit HTTP, WebSocket, Frontend und nativen Entitäten. Dafür zusätzlich `home-assistant-frontend==20261028.8` installieren und folgende Befehle in getrennten Prozessen ausführen:

```sh
python tools/package_release.py --output build
python tests_system/run_ha_system.py --package build/HeatZone-Pilot-0.3.0b4-Integration.zip --config hzp-system-test --report build/core-initial.json
python tests_system/run_ha_system.py --package build/HeatZone-Pilot-0.3.0b4-Integration.zip --config hzp-system-test --phase restart --report build/core-restart.json
```

Der erste Ablauf benötigt einen unbenutzten Testordner namens `hzp-system-*`; der zweite verwendet denselben Ordner. Der HTTP-Server bindet ausschließlich an `127.0.0.1:7183` und wird nach dem Ablauf beendet. Shelly und externe Hardwareerkennung werden ausdrücklich nicht gestartet. Die Systemprüfung ersetzt keine echte Shelly- oder Hardwareabnahme. Unter Windows wird Core für den Test programmgesteuert gestartet; eine unterstützte produktive Windows-Installation wird damit nicht behauptet.

Pakete: `python tools/package_release.py --output <Zielordner>`. Keine persönlichen Konfigurationen, Runtimes, heruntergeladenen Abhängigkeiten oder Caches werden eingepackt.

## Dokumentation

- `docs/ARCHITECTURE.md`: Modulgrenzen und Datenfluss.
- `docs/DEVICE-PROTOCOL.md`: Gerätevertrag und offizielle Quellen.
- `docs/PARAMETERS.md`: Parameter und Einheiten.
- `docs/ENDKUNDENTEST.md`: eigener Einrichtungsdurchlauf ohne Hardware.
- `docs/HARDWARE-TESTPLAN.md`: spätere reale Abnahme.
- `docs/TESTREPORT.md`: tatsächlich durchgeführte Prüfungen und deren Grenzen.
- `CHANGELOG.md`: Versionsänderungen.
- `docs/PUBLISHING.md`: Veröffentlichung, HACS und künftige Updates.

Fehler und Verbesserungsvorschläge können unter https://github.com/Dayrusher/ha-heatzone-pilot/issues gemeldet werden. Bitte Version, Betriebsart und Schritte zum Nachstellen angeben und keine Zugangsdaten oder vollständigen unbereinigten HA-Protokolle veröffentlichen.
