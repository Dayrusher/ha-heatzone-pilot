# Gerätevertrag

Die Software verwendet die Verbindung der offiziellen Shelly-Integration. `native_transport.py` ist die einzige HA-abhängige Brücke; `hardware.py` enthält den Gerätevertrag und `active.py` die bestätigungsbasierte Ausführung. Kein eigener allgemeiner RPC-Dienst und kein zusätzlicher Netzwerkclient werden eingerichtet.

## Aktor

Bei einem zugeordneten Shelly-RPC-Ausgang wird der tatsächliche Kanal der registrierten Entität verwendet. Vor aktiver Regelung werden die benötigten Start-/Eingangs-/Auto-Timer-Einstellungen gesetzt und geprüft. Öffnen verwendet `Switch.Set` mit polaritätsabhängigem `on` und `toggle_after`; Erneuerung setzt denselben Zustand erneut. `Shelly.GetStatus` liefert Ausgang, Timerbeginn und Dauer sowie Gerätezeit für die Berechnung der Restlaufzeit. Ein nicht bestätigter Timer ist ein fehlgeschlagener Befehl. Geschlossen wird ohne `toggle_after`; ein noch aktiver Timer muss anschließend fehlen. Diese Umsetzung beruht auf dem dokumentierten [Switch-Vertrag](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/).

NC bedeutet offen bei EIN, NO offen bei AUS. Der lokale Flip-back-Timer führt jeweils in die Gegenrichtung zurück. Das Modell allein ersetzt keinen realen Firmwaretest. Eine verwertbare Gerätezeit ist für die Rückleseprüfung erforderlich. Nach Stromverlust kann NO ohne Spannung nicht geschlossen gehalten werden.

Ab 0.3.0b5 ergänzt ein persistenter Auto-Timer den einmaligen Schalt-Timer: NC aktiviert `auto_off`, NO `auto_on`, jeweils mit `lease_seconds`. Der andere Auto-Timer wird deaktiviert; Eingang ist `detached`, Startzustand geschlossen. Nur eine abweichende Konfiguration wird geschrieben, anschließend vollständig zurückgelesen. Ohne bestätigte Konfiguration wird kein Öffnungsbefehl ausgeführt.

Am Shelly 1 Gen4 mit Firmware 2.2.0 wurde beobachtet: `Shelly.Reboot` erhält einen geöffneten Relaiszustand, verwirft jedoch `toggle_after`. Mit persistentem Auto-Timer startet nach dem Software-Neustart eine neue volle Frist (`timer_type: auto_off` bzw. `auto_on`). Kurztests bestätigten die autonome Rückstellung beider Polaritäten ohne HA-Schreibbefehle sowie die Verlängerung ohne zusätzlichen Einschaltvorgang. Die ursprüngliche Restlaufzeit wird dabei nicht erhalten; wiederholte Neustarts können die Frist wiederholt verlängern. Stromverlust, Firmwareupdate, volle 24 Stunden und andere Firmwaremodelle sind dadurch nicht geprüft. Es werden keine Skripte oder zusätzlichen Automationen installiert.

## ST1820

Der ST1820 stellt serviceeigene Number-Komponenten bereit. Sie werden über `owner: service:0` und die Rollen `current_temperature` bzw. `target_temperature` adressiert. `Number.Set` schreibt den Sollwert; eine passende gelesene Rückmeldung bestätigt ihn. `Service.GetConfig`/`Service.SetConfig` lesen und schreiben den Geräteoffset. Das sind die dokumentierten Verträge für [ST1820](https://shelly-api-docs.shelly.cloud/gen2/Devices/ShellyX/XT1/LinkedGoSmartHeatingThermostat/) und [XT1-Service](https://shelly-api-docs.shelly.cloud/gen2/Devices/ShellyX/XT1/).

Serviceeigene Temperaturwerte sind laut Vertrag Celsius. `temp_offset` folgt der Anzeigeeinheit; bei Fahrenheit wird eine Temperaturdifferenz mit Faktor 1,8 umgerechnet, ohne einen 32-Grad-Nullpunkt zu addieren.

Der ursprüngliche Geräteoffset wird einmal als Basis gesichert. Die interne Wandtemperatur für einen zusätzlichen HZP-Offset ist gemeldeter Wert minus aktueller Geräteoffset plus Basis. Der manuelle bzw. Rückfalloffset bezieht sich auf diese Basis. Bei gültigen Referenzen ist die angestrebte Gerätekorrektur Referenzmittel minus unkalibrierter Sensorwert. Die Basis verhindert erneute Addition der eigenen Korrektur. Ist eine Offsetänderung bestätigt, aber die nächste Temperaturmeldung noch nicht eingetroffen, wird der alte Sensorbericht weiterhin mit seinem alten Offset interpretiert. Die Anzeige darf später aktualisiert werden; eine gültige Messung wird dadurch nicht künstlich verworfen.

Ab 0.3.0b6 gilt der 15-Minuten-Mindestabstand ausschließlich für automatische Folgekorrekturen. Eine Änderung des Temperaturmodus oder des zugehörigen manuellen bzw. Rückfalloffsets darf eine neue Übertragung ohne diese Frist auslösen. Solange eine Temperaturmeldung nach der vorherigen Änderung fehlt, bleibt der neue Wunsch erhalten und wird erst mit verwertbarer Rückmeldung verarbeitet. Das Zurücksetzen auf 0 stellt die gespeicherte Basis wieder her, setzt sie aber nicht neu. Umbenennen, andere Regelparameter oder Speichern derselben Werte umgehen den Abstand nicht. Die zuletzt verarbeiteten Offseteinstellungen sind nur flüchtige Prozessmetadaten und werden nicht als neue Basis gespeichert.

Die ursprüngliche Basis liegt zusätzlich unter einem eigenen [KVS-Schlüssel](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/KVS/) im ST1820. Eine fehlgeschlagene Metadatenabfrage darf keinen bestehenden Schlüssel überschreiben. Ein beschädigter Schlüssel deaktiviert den Displayabgleich, aber keine weiterhin gültige native ST1820-Temperatur.

Der Schlüssel lautet ab 0.3.0b5 `heatzone_pilot_offset_base_v1`. Der Hersteller dokumentiert die Ablehnung gepunkteter Schlüssel ab Firmware 2.0.1; am ST1820 mit 2.1.0-xc wurde die konkrete Ablehnung des bisherigen Schlüssels bestätigt. Fehlt der neue Schlüssel, wird zuerst der eigene alte Schlüssel `heatzone_pilot.offset_base.v1` gesucht und gegebenenfalls validiert übernommen. Erst wenn beide fehlen, darf der aktuelle Geräteoffset die neue Basis bilden. Alte Schlüssel werden nur gelesen, nicht verändert oder gelöscht. Ein vorhandener neuer Anker hat Vorrang; beschädigte oder nicht lesbare Metadaten erlauben keine neue Basis aus einer möglicherweise bereits korrigierten Anzeige.

## Fehler und Wiederanlauf

Der Sollwertpfad liest unmittelbar vor `Number.Set` die serviceeigene `target_temperature` mit `Number.GetStatus`. Ein Schreib-ACK ersetzt keine passende Rückmeldung. Bestätigungsfrist und Zusatz-Prüfung sowie die Priorität eines abweichenden Wandwerts sind in [Solltemperatur abgleichen](SETPOINT-SYNC.md) beschrieben. Offset-Metadaten und Sollwert-Anforderung bleiben getrennte Aufgaben; das Einlesen eines Wandwerts löst keinen Echo-Schreibauftrag aus.

- Ausgang und neue Lease werden erst nach bestätigter Geräteantwort veröffentlicht. Fehlgeschlagene Anforderungen rollen die vorher bestätigte Freigabe nicht vorwärts.
- Ohne gültige Regeltemperatur keine Erneuerung. Ein gültiger ST1820-Rückfall wird normal verwendet und bleibt eine Information.
- Verlängerungen enthalten keinen zusätzlichen AUS/EIN-Zyklus. Wiederholte Fehler lösen begrenzte Wiederholungen aus; die Störungsdauer bleibt erhalten.
- Ausstehende Offline-Sollwerte werden verworfen. Nach Neustart wird der Wand-Sollwert neu eingelesen; alte Schreibanforderungen werden nicht nachgeholt.
- Der Gerätestatus wird nach HA-Neustart neu gelesen. Eine noch aktive bestätigte lokale Freigabe kann weiterlaufen; unbestätigte gespeicherte Ausgangszustände werden nicht wiederhergestellt.
- Fehler einer Zone verhindern nicht die Prüfung und Regelung unabhängiger Zonen. Geräte-I/O ist zeitlich begrenzt; reine Simulation nutzt diesen Transport nie.
- Die HA-interne Verbindungsschnittstelle ist auf Core 2026.11.3 bezogen. Der entsprechende Zugriff ist in [HA ShellyEntryData](https://github.com/home-assistant/core/blob/2026.11.3/homeassistant/components/shelly/coordinator.py) und der [nativen RPC-Entität](https://github.com/home-assistant/core/blob/2026.11.3/homeassistant/components/shelly/entity.py) nachvollziehbar. Andere Core-Versionen müssen separat geprüft werden.

## Modellunabhängige Aktoren ab 0.3.0b2

Der Shelly-1PM-Modellfilter entfällt. Als native Shelly-RPC-Ausgänge werden die tatsächlichen switch-Komponenten der offiziellen Integration verwendet. Der Ausgangskanal wird aus der registrierten Entitätsbindung abgeleitet und bei jedem Switch-Aufruf geprüft. Ein anderer Kanal darf nicht geschaltet werden. Shelly 1 Gen4 stellt [laut Hersteller](https://shelly-api-docs.shelly.cloud/gen2/Devices/Gen4/Shelly1G4/) switch:0 und Timer bereit; eine konkrete Hardware-/Firmwareabnahme bleibt separat.

Allgemeine HA-Schaltaktoren verwenden switch.turn_on/turn_off. Danach muss die native Entität den angeforderten Zustand melden. Hier wird kein autonomer Geräte-Timer konfiguriert, kein Erfolg eines solchen Timers behauptet und keine herstellerspezifische Konfiguration verändert. Der Schaltzustand kann bei ausgefallenem HA bestehen bleiben. Leistungssensoren sind optional; unklare Zuordnungen bleiben leer.
