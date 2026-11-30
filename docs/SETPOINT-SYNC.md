# Solltemperatur abgleichen

Im Modus **Aktive Regelung** bilden ST1820 und HeatZone-Pilot-Heizzone ein Sollwertpaar. Der ST1820 bleibt über die offizielle Shelly-Integration verbunden. Dafür sind keine zusätzlichen Helfer oder Automationen nötig. In der Simulation sind alle Werte virtuell; im Überwachungsmodus sind Schreibaktionen gesperrt.

## Bedienung

- **HeatZone Pilot → Wandgerät:** Auf der Zonenkarte „Solltemperatur“ wählen und bestätigen. Alternativ die Temperatur der nativen HeatZone-Pilot-Climate-Entität ändern. Derselbe Gerätepfad wird verwendet.
- **Wandgerät → HeatZone Pilot:** Den Sollwert am ST1820 ändern. Nach der nächsten Rückmeldung wird dieser Wert in der Heizzone übernommen. Änderungen an der ursprünglichen Shelly-Climate-Entität werden ebenso übernommen, sobald das Gerät sie zurückmeldet.
- **Bestätigung ausstehend:** Die Zonenkarte zeigt die angeforderte Temperatur separat. Die große Sollwertanzeige und die Regelung verwenden weiterhin den bestätigten Wert. Währenddessen bitte die Rückmeldung abwarten; eine zweite Anforderung wird abgewiesen.
- **Nicht bestätigt:** Der bisherige Sollwert bleibt gültig. Im Live-Monitor und auf der Zonenkarte steht die fehlgeschlagene Anforderung. Verbindung und Wandwert prüfen und bei Bedarf ausdrücklich erneut anfordern.

## Ablauf und Konflikte

Vor einem Schreibauftrag wird der Wandwert frisch gelesen. So wird ein älterer HA-Zwischenstand nicht als nachträgliche Wandänderung interpretiert. Ein erfolgreicher Schreibaufruf allein ist noch keine Bestätigung. Solange eine Bestätigung aussteht, plant die Integration nach dem jeweiligen Prüflauf eine weitere Prüfung nach einer Sekunde. Die normale Zustandsüberwachung bleibt aktiv.

Der angeforderte Wert gilt erst bei passender Geräterückmeldung als bestätigt. Meldet das Gerät stattdessen einen vom unmittelbar vor dem Schreiben gelesenen Wert abweichenden Sollwert, wird dieser übernommen und die Anforderung beendet. So werden Wandänderungen und vom Gerät angepasste Werte berücksichtigt. Die Integration kann nahezu gleichzeitige Bedienvorgänge nicht anhand einer gemeinsamen Uhr exakt zeitlich ordnen.

Die Bestätigungsfrist beträgt 15 Sekunden ab Anforderung; laufende, begrenzte Gerätezugriffe können den Zeitpunkt der Anzeige beeinflussen. Bei Ablauf wird der zuletzt gelesene Wandwert verwendet und die Anforderung als nicht bestätigt angezeigt. Ein unverändert alter Wert ist keine Entwarnung. Ein später geänderter Wandwert oder eine neue ausdrückliche Anforderung beendet diesen Zustand.

Ein bloßes Einlesen sendet keinen Schreibauftrag zurück. Offline-Anforderungen werden abgewiesen. Bei Verbindungsverlust werden ausstehende Anforderungen beendet. Nach Wiederverbindung und Neustart wird der Wandwert neu übernommen; gespeicherte Präferenzen lösen keinen nachträglichen Schreibauftrag aus.

## Eigener Gerätetest

Erst nach eigener Einrichtung und ausdrücklich gewählter aktiver Regelung:

1. Wandwert und bestätigten Sollwert im Live-Monitor vergleichen.
2. In HeatZone Pilot einen anderen Sollwert wählen. Angeforderten Wert, anschließende Bestätigung und Anzeige am ST1820 prüfen.
3. Am ST1820 einen anderen Sollwert einstellen. Prüfen, ob Live-Monitor und native HeatZone-Pilot-Climate-Entität denselben Wert übernehmen.
4. Den Sollwert über die native HeatZone-Pilot-Climate-Entität ändern und die Rückmeldung am Wandgerät prüfen.

Diese Schritte sind eine Anleitung für die spätere Geräteabnahme. Die automatisierten Tests führen sie mit emulierten Geräten durch, ohne eine persönliche HA-Installation zu verwenden.
