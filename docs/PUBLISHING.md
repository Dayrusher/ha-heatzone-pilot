# GitHub, HACS und Updates

Repository: https://github.com/handyday9-dotcom/ha-heatzone-pilot

## Was veröffentlicht wird

Eine Custom Integration unter `custom_components/heatzone_pilot`, MIT-Lizenz, Anleitung, Dokumentation, Tests und Entwicklungswerkzeuge. HACS lädt ausschließlich die Integrationsdateien aus diesem Ordner. Die eigenständige Browser-Testdatei wird als Release-Download bereitgestellt. Interne Arbeitsnotizen, persönliche HA-Konfigurationen, Abhängigkeiten und Zugangsdaten werden nicht veröffentlicht.

`hacs.json` definiert Name, README-Anzeige und Mindest-Core-Version. Das Integrationsmanifest nennt Dokumentation, Fehlermeldungen, Betreuer und Version. Lokale Brand-Dateien liegen unter `custom_components/heatzone_pilot/brand`; eine Aufnahme in das zentrale HA-Brands-Repository ist dafür nicht erforderlich.

HACS kann das öffentliche Projekt zunächst als benutzerdefiniertes Repository verwalten. Eine Aufnahme in die reguläre HACS-Liste ist ein separater späterer Schritt; sie wird durch das Anlegen dieses Repositorys nicht behauptet.

## Versionsablauf für den Betreiber

1. Änderungen umsetzen und prüfen.
2. Versionsnummer gemeinsam aktualisieren, zum Beispiel mit `python tools/set_version.py 0.3.0b2`. Dieser Befehl ist ein Entwicklungswerkzeug; Nutzer benötigen dafür kein Python.
3. Passende Versionshinweise unter `docs/releases/0.3.0b2.md` und im Changelog schreiben. Die Hinweise sollen Verhalten, Änderungen und den tatsächlichen Prüfstand beschreiben.
4. Änderungen nach `main` übernehmen. Unter **Actions** müssen Software quality sowie HACS and Hassfest erfolgreich sein.
5. Einen Tag mit exakt derselben Version und `v` davor erstellen, zum Beispiel `v0.3.0b2`. Der Release-Workflow prüft diesen Stand erneut und veröffentlicht anschließend die Download-Dateien. Versionen mit `a`, `b` oder `rc` werden automatisch als Vorabversion gekennzeichnet.

Alternativ kann **Actions → Release → Run workflow** verwendet werden. Die Vorauswahl erzeugt einen unveröffentlichten Entwurf. Für eine direkte Veröffentlichung die Option „Create an unpublished release draft“ deaktivieren. Bereits vorhandene Release-Versionen werden nicht überschrieben; jede Änderung bekommt eine neue Version.

Ein Tag allein ist noch kein HACS-Release. HACS benötigt den anschließend veröffentlichten GitHub-Release. Für Betas müssen Anwender die Anzeige von Vorabversionen aktivieren.

## Update bei Anwendern

HACS bietet die neue Version an. Anwender lesen die Versionshinweise, erstellen eine Sicherung, installieren das Update und starten HA neu. Den bestehenden Integrationseintrag zum Aktualisieren behalten; Zonen und Einstellungen liegen im separaten HA-Store. Bei späteren Änderungen am Speicherformat muss eine Migration implementiert und geprüft werden.

HACS installiert Programmdateien. Es richtet keine Zonen ein und ersetzt weder die Shelly-Integration noch die eigene Einrichtung. Ein erfolgreicher Software-Release bedeutet nicht, dass jede Firmware oder neuere HA-Version geprüft ist.

## Automatisierte Prüfungen

- Software quality: Fach-/Geräteemulation, Frontend, Vergleich des Browsersimulators, HA-Verträge und zwei echte isolierte Core-Systemabläufe.
- HACS and Hassfest: offizielle HACS-Prüfung und HA-Metadatenprüfung auf GitHub.
- Release: wartet auf beide Workflows, prüft Repository und Version/Tag, erzeugt Pakete und Browserdatei und legt den Release an.

Unter Windows können HACS/Hassfest mangels Docker nicht vollständig lokal ausgeführt werden. Dafür ist der tatsächliche Status der GitHub-Actions maßgeblich; lokale Vorprüfungen werden nicht als bestandener offizieller HACS-Lauf bezeichnet.

## Quellen

- [HACS-Veröffentlichung](https://hacs.dev/docs/publish/start/)
- [Integrationsanforderungen](https://hacs.dev/docs/publish/integration/)
- [HACS-Validierung](https://hacs.dev/docs/publish/action/)
- [Lokale Brand-Dateien](https://contributors.home-assistant.io/core/integrations/brands/)
