# Parameter

Alle Temperaturwerte der Fachlogik sind Celsius. Der HA-Leseadapter wandelt Fahrenheit-Eingänge in Celsius um. Die folgenden Angaben beziehen sich auf die Verwaltungsoberfläche; interne gespeicherte Zeiten sind Sekunden.

| Parameter | Startwert | Bereich / Bedeutung |
|---|---:|---|
| Name | leer | Pflichtfeld, bis 100 Zeichen |
| Etage / Gruppe | leer | Optionale Gruppierung, bis 100 Zeichen |
| ST1820 | keine Zuordnung | Native `climate`-Entität aus der offiziellen Shelly-Integration; in Simulation virtuell |
| Aktor | keine Zuordnung | Geeignete normale HA-`switch`-Entität; in Simulation virtuell |
| Stellantrieb | NC | NC oder NO pro Zone |
| Temperaturmodus | manuell | ST1820 plus Offset oder externe Referenzen |
| Zusätzlicher Offset | 0 °C | −10 bis +10 °C auf den gemeldeten ST1820-Wert |
| Rückfalloffset | 0 °C | −10 bis +10 °C; 0 bedeutet keine zusätzliche Rückfallkorrektur |
| Referenzen | keine | Bis 20 gültige Temperaturentitäten; mindestens eine im Referenzmodus |
| Mindestöffnungszeit | 60 min | 0 bis 1440 min; normale Regelwechsel |
| Mindestschließzeit | 30 min | 0 bis 1440 min; normale Regelwechsel |
| Einschaltdifferenz | 0,3 °C | 0,05 bis 5 °C unter Sollwert |
| Ausschaltdifferenz | 0,2 °C | 0,05 bis 5 °C über Sollwert |
| Glättungszeit | 10 min | 0 bis 60 min; 0 deaktiviert die Glättung |
| Maximales Alter externer Meldungen | 30 min | 1 bis 1440 min; an reale Sensor-Meldeintervalle anpassen |
| Minimaler Sollwert | 5 °C | 5 bis 35 °C, muss kleiner als der Maximalwert sein |
| Maximaler Sollwert | 30 °C | 5 bis 35 °C |
| Sollwertschritt | 0,5 °C | 0,1 / 0,5 / 1 °C; reale Geräteschrittweite muss später geprüft werden |
| Heizfreigabe | 24 h | 10 min bis 24 h, nur bei unterstütztem Geräte-Timer |
| Erneuerung | 5 min | 30 s bis 60 min, muss kleiner als die halbe Freigabedauer sein |

Der Start-Sollwert einer virtuellen Testzone ist 21 °C, begrenzt auf den gewählten Sollwertbereich und gerundet auf die eingestellte Schrittweite. Er ist ein Simulatorwert, keine persönliche Heizvorgabe. Änderungen des Bereichs bleiben auch beim nächsten Regeldurchlauf und nach einem Neustart erhalten. Im Monitoringmodus wird der reale Sollwert vom Wandgerät gelesen; er wird nicht durch einen Schreibbefehl auf die konfigurierten Grenzen verändert.

Die Glättungszeit ist eine Zeitkonstante für die Gewichtung neuer Messwerte, keine feste Wartezeit. 0 schaltet die Glättung aus. Bei einer neuen Temperaturquelle und nach Steuerungspause, Sommerbetrieb oder ausgeschalteter Zone wird mit einem frischen Wert begonnen. Die Startwerte für Glättung, Hysterese und 60/30-Minuten-Mindestzeiten bleiben gemeinsam anhand späterer Messkurven abzustimmen.

Manueller Offset und Rückfalloffset beziehen sich auf die gespeicherte ursprüngliche ST1820-Basis. 0 stellt diese Basis wieder her. Aktive Regelung überträgt die Korrektur im unterstützten Gerätebereich (Softwaregrenze ±5 °C Geräteoffset); außerhalb dieses Bereichs bleibt eine gültige Regeltemperatur verwendbar und der Live-Monitor zeigt die Grenze an. Automatische Geräteanpassungen erfolgen höchstens alle 15 Minuten. Bewusste Änderungen des jeweils wirksamen Offsetparameters warten seit 0.3.0b6 nicht auf diese Frist; eine noch ausstehende frische Temperaturmeldung nach der vorherigen Korrektur wird weiterhin abgewartet. Simulation und Überwachung schreiben keinen Geräteoffset.

## Meldungsregeln

Jede Regel besitzt Name, Aktivierung, Verzögerung, Zeitbezug, Auslöser und optionale Zonenauswahl. Empfänger und Entwarnung gelten global. Leere Zonenauswahl bedeutet alle Zonen. Null Regeln oder global abgeschaltete Meldungen sind erlaubt. Die Regelung und der Watchdog werden dadurch nicht deaktiviert.

Voreinstellungen: Information nach 15 min, Störung nach 15 min, Erinnerung nach 6 h; Freigabewarnung nach 23 h seit letzter Freigabe und Ablaufmeldung nach 24 h seit letzter Freigabe. Ohne vorherige Freigabe gibt es keine Freigabeablauf-Meldung. Alle Schwellen sind bearbeitbar.

## Anzeige und technische Grenzen

- `ST1820-Messwert` ist ein Geräte-Meldewert, kein zugesicherter Rohwert ohne geräteeigene Kalibrierung.
- `Ventil offen/geschlossen` wird aus dem Relaiszustand und NC/NO abgeleitet. Eine physische Positionsrückmeldung wird nicht verwendet.
- `Öffnungsdauer` und `Öffnungszyklen` werden in 0.2.1 nur im Simulator berechnet; reale Monitoringdaten werden nicht als geprüfte Laufzeitmessung ausgegeben.
- Elektrische Leistung der Antriebe ist keine abgegebene Heizenergie. Falls eine Leistungsentität zum ausgewählten Shelly-Gerät vorhanden ist, wird sie in Watt angezeigt; ohne Messung bleibt die Anzeige leer. Eine automatische Leistungsdiagnose ist in 0.2.1 noch nicht enthalten.
- Aktive Regelung enthält den Geräteoffset-/Displayabgleich. Ein eigener gespeicherter Basisoffset verhindert erneute Addition. Updates höchstens alle 15 Minuten, Mindeständerung 0,1 °C und Softwarebereich ±5 °C; erforderliche größere Korrekturen machen die Regeltemperatur nicht ungültig. Tatsächliches Display- und Firmwareverhalten ist später am Gerät zu prüfen.

Ab 0.3.0b2 ist keine Leistungsmessung und kein bestimmtes Aktormodell erforderlich. Shelly 1 Gen4 über die offizielle Shelly-Integration nutzt den lokalen Timer. Allgemeine HA-Schalter ohne unterstützten Geräte-Timer haben keine von HeatZone Pilot eingerichtete Abschaltung bei HA-Ausfall; Timerfelder werden für diese Aktoren nicht angeboten.
