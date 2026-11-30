# Endkundentest ohne Hardware

Der Test beginnt leer. Keine persönlichen Etagen, Geräte oder Sollwerte werden vorab eingerichtet. Eine frei benannte Software-Testzone genügt.

## Einrichtung

1. Lokalen Simulator starten oder die Integration selbst in der Betriebsart **Simulation** hinzufügen.
2. **Zone hinzufügen** öffnen. Namen selbst vergeben; Gruppe optional.
3. Virtuelle Hardware prüfen und NC auswählen.
4. **Externe Referenzsensoren** wählen, zwei virtuelle Sensoren und einen Rückfalloffset von −1,5 °C einstellen.
5. Die Startwerte 60/30 Minuten sowie 24 Stunden prüfen; beliebige Änderungen sind möglich.
6. Die Zusammenfassung kontrollieren. Hardwareprüfungen müssen weiterhin **offen** sein.
7. Zone anlegen. Keine YAML-Datei, Helfer oder Automation ist nötig.

## Referenzsensoren

Im Live-Monitor **Gerätewerte simulieren** öffnen:

| Eingabe | Erwartung |
|---|---|
| Referenz 1 = 21,2 °C; Referenz 2 = 21,6 °C | Regeltemperatur 21,4 °C |
| Referenz 1 als Ausfall markieren | Referenz 2 wird benutzt; Information |
| Beide Referenzen ausgefallen; ST1820 = 23 °C; Rückfalloffset −1,5 °C | Regeltemperatur 21,5 °C, Quelle ST1820-Rückfall; kein Temperatur-Alarm |
| Referenzen ausgefallen und ST1820 nicht erreichbar | Keine Regeltemperatur; Temperaturfehler, keine neue Freigabe |
| Referenzen wiederherstellen | Referenzmittelwert wird wieder benutzt |

## Trägheit und Mindestzeiten

1. Einen niedrigen gültigen Messwert einstellen und Zeit vorspulen, bis die Zone öffnet. Bei aktivierter Glättung kann das einige virtuelle Minuten dauern.
2. Messwert deutlich über Sollwert setzen. Die Zone muss bis zum Ablauf der Mindestöffnungszeit offen bleiben.
3. Danach schließen lassen; erneut kalten Messwert einstellen. Die Mindestschließzeit muss das sofortige Wiederöffnen verhindern.
4. Sommerbetrieb oder Zone AUS muss eine offene Zone sofort schließen, auch vor Ablauf der normalen Mindestöffnungszeit.

## Watchdog-Modell

1. Mit gültiger Temperatur eine Heizanforderung herstellen und auf **Relais EIN** bei NC achten.
2. Restliche Heizfreigabe im Monitor prüfen.
3. **HA-Ausfall simulieren** wählen und **+24 Stunden** drücken.
4. Der virtuelle lokale Timer muss die Zone schließen. Ein Ereignis muss den Ablauf anzeigen.
5. Während der simulierten HA-Pause werden keine neuen zentralen Freigaben oder echten Nachrichten erzeugt.
6. **HA wiederherstellen** wählen. Nach gültiger Neubewertung und gegebenenfalls verbleibender Mindestschließzeit wird normal weitergeregelt.

Das ist ein Softwaretest und ersetzt keinen Ausfalltest am realen Shelly.

## Sollwerte und NO

- Den Sollwert in der Übersicht ändern. Danach den Wand-Sollwert im Simulator ändern. Beide Bedienrichtungen müssen in der Anzeige zusammenlaufen.
- ST1820 im Simulator offline setzen und einen Sollwert über die Zonenübersicht anfordern. Die Änderung muss fehlschlagen und darf später nicht überraschend nachgeholt werden.
- Eine zweite virtuelle NO-Zone anlegen. Bei geöffnetem Ventil muss das Relais AUS, bei geschlossenem Ventil EIN sein.

## Meldungen und Bedienbarkeit

- Meldungsregel hinzufügen, ändern und entfernen.
- Benachrichtigungen global ausschalten. Regelung und Lease-Modell müssen weiterlaufen.
- Eine Regel auf eine einzelne Zone begrenzen.
- Eine Testmeldung auslösen. In der Simulation erscheint sie ausschließlich im Ereignisprotokoll.
- DE/EN sowie Hell/Dunkel im lokalen Simulator ausprobieren.
- Konfiguration exportieren und prüfen, dass sie nur die selbst angelegten Testdaten enthält.

Bitte Fehler mit Version, Schrittfolge, erwartetem und tatsächlichem Verhalten festhalten. Ein Screenshot kann helfen. Zugangsdaten oder komplette unbereinigte HA-Diagnosen sind dafür nicht erforderlich.
