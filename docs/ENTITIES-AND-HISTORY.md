# Entitäten und Verläufe

## Zusätzliche Entitäten je Heizzone

| Name | Typ | Bedeutung |
| --- | --- | --- |
| Störung | Binärsensor, Diagnose | Ein bei fehlender gültiger Regeltemperatur, fehlendem/fehlgeschlagenem Aktorzugriff oder Sollwert-Synchronisationsfehler. Das Attribut `issues` nennt die Ursachen. |
| Ventil offen | Binärsensor | Aus Relais und NC-/NO-Polarität abgeleitet. Unbekannt, wenn die Rückmeldung fehlt oder die Ausführung fehlgeschlagen ist. Keine physische Positionsmessung. |
| Geglättete Regeltemperatur | Temperatursensor | Der Wert nach der konfigurierten Glättung. Ohne gültigen Wert oder bei zurückgesetztem Filter unbekannt. Bei Glättung 0 entspricht er dem aktuellen Regeltemperaturwert. |
| Regelabweichung | Temperaturdifferenz | Solltemperatur minus geglättete Regeltemperatur. Positiv bedeutet unter Soll, negativ über Soll. Verwendet die HA-Geräteklasse `temperature_delta`, damit auch Fahrenheit korrekt als Differenz umgerechnet wird. |
| Schaltsperre verbleibend | Dauersensor in Sekunden | Verbleibende Mindestzeit, wenn sie einen sonst erforderlichen Regelwechsel verhindert. 0 bedeutet keine aktuell blockierende Mindestzeit. |

Ein gültiger ST1820-Rückfall nach Ausfall der Referenzsensoren bleibt eine Information und schaltet den Störungs-Binärsensor allein nicht ein. Der Binärsensor zeigt Störungen sofort, unabhängig von der Verzögerung konfigurierter Benachrichtigungsregeln. Vor der ersten Auswertung sind die Binärzustände unbekannt.

Die bisherigen Entitäts-IDs bleiben bestehen. Insbesondere bleibt der bisherige Ventil-Textsensor erhalten. Die fünf zusätzlichen Entitäten haben deutsche und englische Namen und werden beim Raumgerät angezeigt. Der globale Schalter **HeatZone Pilot Sommerbetrieb** bleibt unter den Integrationseinträgen/Entitäten auffindbar und gilt für alle Zonen.

## Öffnungsdauer und Öffnungszyklen

Beide vorhandenen Zähler liefern jetzt auch im Echtbetrieb Werte, ebenso im lesenden Überwachungsmodus. Gezählt werden beobachtete Übergänge von geschlossen nach offen. Eine erste offene Rückmeldung nach Start oder Verbindungsunterbrechung erzeugt keinen erfundenen neuen Öffnungszyklus. Fehlgeschlagene Befehle zählen nicht.

Die Dauer wird näherungsweise aus aufeinanderfolgenden Rückmeldungen ermittelt. Ein bekannter lokaler Abschaltzeitpunkt begrenzt das gezählte Intervall. Ohne Rückmeldung wird das Intervall unterbrochen; Verbindungs- und HA-Ausfallzeiten werden nicht nachträglich als geöffnet angenommen. Die Summen sind keine physische Ventilmessung und kein Wärmemengenzähler.

Summen werden beim geordneten Beenden sowie regelmäßig etwa minütlich gespeichert. Bei abruptem Abbruch kann der noch nicht gespeicherte Anteil seit der letzten Speicherung fehlen. Nach Neustart werden nur Summen geladen, keine Ausgangszustände, Timer oder laufenden Zeitintervalle. Die Zählung beginnt ab dieser Version; frühere Laufzeiten werden nicht rekonstruiert. Die Simulation behält ihre bisherigen sitzungsbezogenen Modellzähler.

## Diagramm bedienen

Im Reiter **Verläufe** zuerst eine Zone und dann den Zeitraum wählen:

- Letzte Stunde, letzte 12 oder 24 Stunden, letzte 7 oder 30 Tage.
- Kalenderwoche ab Montag oder Kalendermonat. Der aktuelle Zeitraum reicht bis jetzt; Vor-/Zurück zeigt die vorherigen Wochen oder Monate.
- Eigener Zeitraum mit Von/Bis, höchstens 93 Tage pro Abfrage. Zukünftige oder umgekehrte Bereiche werden abgewiesen.

Vor-/Zurück verschiebt die gewählte Periode. „Aktualisieren“ liest die Daten erneut. Die aktuellen Verläufe werden beim offenen Reiter etwa minütlich nachgeladen. Kalender und Beschriftungen verwenden die lokale Zeitzone des Browsers.

Mit der Maus ins Diagramm gehen oder auf dem Handy antippen: Eine senkrechte Markierung und die Wertebox zeigen Zeitpunkt, Regeltemperatur, Solltemperatur und ST1820-Messwert am gewählten Datenpunkt. Das Diagramm ist per Tab erreichbar; Links/Rechts bewegen den Datenpunkt, Pos1/Ende springen an die Ränder, Escape blendet die Box aus. Fehlende Werte werden als Strich angezeigt und nicht als 0 ersetzt. Sollwertänderungen werden als Stufen dargestellt.

## Datenquelle und Aufbewahrung

Im Echtbetrieb verwendet die Oberfläche die bestehende authentifizierte HA-History-WebSocket-Schnittstelle für die zugeordneten nativen Sensoren. Die Entitäten werden aus der HA-Registry bestimmt; umbenannte Entitäts-IDs werden berücksichtigt. Es werden keine Geräte direkt abgefragt und keine Recorder-Einstellungen geändert.

Für längere Verläufe müssen HA History und Recorder vorhanden sein und die Sensoren tatsächlich aufzeichnen. Angezeigt werden nur noch aufbewahrte Daten. Eine Auswahl von 30 Tagen erzeugt keine fehlenden Daten und verlängert keine Aufbewahrungsfrist. Ausgeschlossene Sensoren, gelöschte Historie oder fehlende Aufzeichnung bleiben leer. Bei fehlender Anbindung erscheint ein Hinweis. Regelung und neue Statusentitäten funktionieren unabhängig von dieser Diagrammanbindung.

In der Simulation stammen die Kurven ausschließlich aus der laufenden virtuellen Sitzung; es erfolgen keine Recorder-Abfragen. Große Kurven werden für die Darstellung reduziert, wobei Spitzen und Datenlücken berücksichtigt werden. Die Wertebox verwendet weiterhin die geladenen Datenpunkte.
