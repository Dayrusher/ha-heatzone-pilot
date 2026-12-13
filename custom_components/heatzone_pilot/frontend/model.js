/** Pure view helpers. No network, dependencies, or Home Assistant internals. */
import {
  CHART_LAYOUT,
  HISTORY_SERIES,
  heatingIntervals,
  curvePath,
} from "./history.js";
export const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
export const temperature = (value) =>
  typeof value === "number" && Number.isFinite(value)
    ? `${value.toFixed(1)} °C`
    : "—";
export const validHumidity = (value) =>
  typeof value === "number" &&
  Number.isFinite(value) &&
  value >= 0 &&
  value <= 100;
export const humidity = (value) =>
  validHumidity(value) ? `${value.toFixed(1)} %` : "—";
export const duration = (value) =>
  value == null
    ? "—"
    : value < 60
      ? `${Math.ceil(value)} s`
      : value < 3600
        ? `${Math.ceil(value / 60)} min`
        : `${(value / 3600).toFixed(1)} h`;

const ERRORS = {
  contacts: ["Fensterkontakte prüfen.", "Check window contacts."],
  import_empty: [
    "Import nur in eine leere Zonenliste.",
    "Import requires an empty zone list.",
  ],
  notifications_disabled: [
    "Benachrichtigungen sind ausgeschaltet.",
    "Notifications are disabled.",
  ],
  notification_delivery_failed: [
    "Mindestens ein Ziel konnte nicht erreicht werden.",
    "At least one destination failed.",
  ],
  unsupported_temperature_sensor: [
    "Wähle einen gültigen Temperatursensor aus.",
    "Select a valid temperature sensor.",
  ],
  unsupported_humidity_sensor: [
    "Wähle einen gültigen Luftfeuchtigkeitssensor aus.",
    "Select a valid humidity sensor.",
  ],
  unsupported_target: [
    "Dieses Thermostat unterstützt keinen einzelnen Sollwert. Deaktiviere den Sollwertabgleich oder wähle ein geeignetes Gerät.",
    "This thermostat does not support a single target. Disable setpoint synchronization or select a suitable device.",
  ],
  ventilation_temperature_thresholds: [
    "Der Temperaturgrenzwert ohne Feuchtebestätigung darf nicht kleiner als der kombinierte Grenzwert sein.",
    "The temperature-only threshold must not be smaller than the corroborated threshold.",
  ],
  ventilation_notification_times: [
    "Die Schließerinnerung darf nicht vor dem ersten Lüftungshinweis liegen.",
    "The window-check reminder must not precede the first airing notice.",
  ],
  ventilation_config: [
    "Bitte die Lüftungseinstellungen prüfen.",
    "Please check the airing settings.",
  ],
  invalid_device_response: [
    "Die Geräterückmeldung ist unvollständig oder ungültig. Eine neue Freigabe wird nicht bestätigt.",
    "Device feedback is incomplete or invalid. No new lease is confirmed.",
  ],
  actuator_config_not_confirmed: [
    "Die benötigte Aktorkonfiguration wurde nicht bestätigt.",
    "The required actuator configuration was not confirmed.",
  ],
  actuator_status_invalid: [
    "Der Aktor meldet keinen gültigen Ausgangszustand oder eine Gerätestörung.",
    "The actuator reports an invalid output state or a device fault.",
  ],
  lease_not_confirmed: [
    "Der lokale Ausfalltimer wurde nicht bestätigt. Die Öffnungsanforderung gilt als fehlgeschlagen.",
    "The local lease timer was not confirmed. Opening was not accepted.",
  ],
  output_not_confirmed: [
    "Der Relaiszustand wurde nicht bestätigt.",
    "The relay state was not confirmed.",
  ],
  timer_cancel_not_confirmed: [
    "Ein noch aktiver Timer konnte nicht bestätigt gelöscht werden.",
    "Cancellation of an active timer could not be confirmed.",
  ],
  device_command_failed: [
    "Der Gerätebefehl ist fehlgeschlagen. Die letzte bestätigte Freigabe wird nicht verlängert.",
    "The device command failed. The last confirmed lease is not extended.",
  ],
  setpoint_not_confirmed: [
    "Die Sollwertänderung ist fehlgeschlagen und wird nicht vorgemerkt.",
    "The setpoint change failed and is not queued.",
  ],
  shelly_connection_unavailable: [
    "Die Verbindung der offiziellen Shelly-Integration ist nicht verfügbar.",
    "The official Shelly integration connection is unavailable.",
  ],
  device_restart_required: [
    "Das Gerät meldet einen erforderlichen Neustart. Bitte den Gerätestatus prüfen.",
    "The device reports a required restart. Check its status.",
  ],
  hardware_writes_locked: [
    "Diese Betriebsart liest Geräte nur. Geräteänderungen benötigen die Betriebsart Aktive Regelung.",
    "This operating mode is read only. Device changes require Active control mode.",
  ],
  thermostat_offline: [
    "Das Wandthermostat ist nicht erreichbar. Die Änderung wurde nicht vorgemerkt.",
    "The wall thermostat is offline. The change was not queued.",
  ],
  controller_paused: [
    "Die Regelung ist pausiert. Stelle zunächst den simulierten HA-Betrieb wieder her.",
    "The controller is paused. Restore the simulated HA first.",
  ],
  synchronization_pending: [
    "Bitte die Rückmeldung der vorherigen Sollwertänderung abwarten.",
    "Please wait for the previous setpoint change to be acknowledged.",
  ],
  disable_zone_before_edit: [
    "Schalte die Zone vor einer Konfigurationsänderung aus.",
    "Switch the zone off before changing its configuration.",
  ],
  disable_zone_before_delete: [
    "Schalte die Zone vor dem Entfernen aus.",
    "Switch the zone off before removing it.",
  ],
  duplicate_thermostat: [
    "Dieses Wandthermostat ist bereits einer anderen Zone zugeordnet.",
    "This wall thermostat is already assigned to another zone.",
  ],
  duplicate_actuator: [
    "Dieser Aktor ist bereits einer anderen Zone zugeordnet.",
    "This actuator is already assigned to another zone.",
  ],
  unsupported_thermostat: [
    "Wähle ein geeignetes Thermostat aus. Im ST1820-Modus ist ein ST1820 aus der offiziellen Shelly-Integration erforderlich.",
    "Select a suitable thermostat. ST1820 mode requires an ST1820 from the official Shelly integration.",
  ],
  unsupported_actuator: [
    "Wähle einen geeigneten Schaltaktor aus Home Assistant aus.",
    "Select a suitable switch actuator from Home Assistant.",
  ],
  unsupported_reference: [
    "Mindestens ein ausgewählter Referenzsensor ist nicht mehr verfügbar.",
    "At least one selected reference sensor is no longer available.",
  ],
  references_required: [
    "Wähle mindestens einen Referenzsensor aus.",
    "Select at least one reference sensor.",
  ],
  target_range: [
    "Der minimale Sollwert muss kleiner als der maximale Sollwert sein.",
    "The minimum target must be lower than the maximum target.",
  ],
  target: [
    "Der Sollwert liegt außerhalb des zulässigen Bereichs.",
    "The target is outside the allowed range.",
  ],
  renew_interval: [
    "Die Freigabe muss öfter als innerhalb ihrer halben Laufzeit erneuert werden.",
    "The renewal interval must be shorter than half of the lease duration.",
  ],
  rule_issues: [
    "Jede Meldungsregel benötigt mindestens einen Auslöser.",
    "Every notification rule needs at least one trigger.",
  ],
  unknown_notification_target: [
    "Mindestens ein ausgewählter Benachrichtigungsempfänger ist nicht verfügbar.",
    "At least one selected notification destination is unavailable.",
  ],
  integration_unloaded: [
    "Die Integration ist nicht geladen. Bitte erneut verbinden.",
    "The integration is not loaded. Please reconnect.",
  ],
  configuration_changed_reload: [
    "Die Konfiguration wurde zwischenzeitlich verändert. Bitte das Formular neu öffnen.",
    "The configuration changed in the meantime. Please reopen the form.",
  ],
};

export function errorText(message, lang = "de") {
  const key = Object.keys(ERRORS).find((key) => String(message).includes(key));
  return key
    ? ERRORS[key][lang === "en" ? 1 : 0]
    : lang === "en"
      ? "The action failed. Check your inputs and the connection."
      : "Die Aktion ist fehlgeschlagen. Prüfe die Eingaben und die Verbindung.";
}
export const REASONS = {
  sensor: ["Temperatursensor mit Offset", "Temperature sensor with offset"],
  thermostat: ["Raumthermostat mit Offset", "Room thermostat with offset"],
  local: ["Sollwert nur in HeatZone", "Setpoint managed in HeatZone"],
  setpoint_local: ["HeatZone-Sollwert geändert", "HeatZone target changed"],
  ventilation: [
    "Heizpause wegen vermutetem Lüften",
    "Heating paused for inferred airing",
  ],
  ventilation_settings_saved: [
    "Lüftungseinstellungen gespeichert",
    "Airing settings saved",
  ],
  ventilation_open: ["Lüften vermutet", "Airing inferred"],
  ventilation_reminder: ["Bitte Fenster prüfen", "Please check the windows"],
  ventilation_ended: ["Lüftungssignal abgeklungen", "Airing signal subsided"],
  using_reported_temperature: [
    "ST1820-Meldewert unverändert; Offset-Metadaten fehlen",
    "Using the ST1820 report unchanged; offset metadata unavailable",
  ],
  offset_baseline_unavailable: [
    "ST1820-Basisoffset nicht lesbar; Display-Abgleich ausgesetzt",
    "ST1820 baseline unavailable; display synchronization paused",
  ],
  actuation_failed: ["Schaltbefehl nicht bestätigt", "Actuation not confirmed"],
  confirmed: ["Ausgang und Timer bestätigt", "Output and timer confirmed"],
  observed: ["Gerätestatus zurückgelesen", "Device status read back"],
  observing: ["Gerätestatus wird gelesen", "Reading device status"],
  awaiting_temperature_report: [
    "Neue Temperaturmeldung nach Offsetänderung ausstehend",
    "Awaiting a new temperature report after offset change",
  ],
  offset_rate_limited: [
    "Automatischer Offsetabgleich: 15-Minuten-Abstand",
    "Automatic offset update: 15-minute interval",
  ],
  offset_not_confirmed: [
    "Geräteoffset nicht bestätigt",
    "Device offset not confirmed",
  ],
  device_offset_range: [
    "Korrektur außerhalb des Gerätebereichs; Regeltemperatur bleibt gültig",
    "Correction exceeds device offset range; control temperature remains valid",
  ],
  initializing: ["Initialisierung", "Initializing"],
  heating: ["Heizt", "Heating"],
  satisfied: ["Sollwert erreicht", "Target reached"],
  minimum_on: ["Mindestöffnungszeit", "Minimum open time"],
  minimum_off: ["Mindestschließzeit", "Minimum closed time"],
  no_temperature: ["Keine gültige Temperatur", "No valid temperature"],
  summer: ["Sommerbetrieb", "Summer mode"],
  disabled: ["Zone ausgeschaltet", "Zone off"],
  lease_expired: ["Heizfreigabe abgelaufen", "Heating lease expired"],
  controller_paused: ["HA-Ausfall simuliert", "Simulated HA outage"],
  valve_exercise: ["Ventilschutz aktiv", "Valve exercise active"],
  exercise_ended: ["Ventilschutz beendet", "Valve exercise finished"],
  window_open: ["Fenster offen", "Window open"],
  battery_low: ["Batterie schwach", "Low battery"],
  target_limited: ["Sollwert begrenzt", "Setpoint limited"],
  actuator_unavailable: ["Aktor nicht erreichbar", "Actuator unavailable"],
  monitor_only: ["Nur Überwachung", "Monitoring only"],
  references: ["Referenzmittelwert", "Reference average"],
  st1820: ["ST1820 mit Offset", "ST1820 with offset"],
  fallback: [
    "Hauptquelle mit Rückfalloffset",
    "Primary source with fallback offset",
  ],
  none: ["Keine", "None"],
  reference_partial: [
    "Einzelne Referenzsensoren fehlen",
    "Some reference sensors unavailable",
  ],
  reference_fallback: ["Rückfall auf ST1820 aktiv", "ST1820 fallback active"],
  synchronized: ["Synchronisiert", "Synchronized"],
  pending: ["Bestätigung ausstehend", "Awaiting acknowledgement"],
  offline: ["Thermostat nicht erreichbar", "Thermostat offline"],
  not_confirmed: ["Sollwert nicht bestätigt", "Setpoint not confirmed"],
  device_changed: ["Wandgerät-Wert übernommen", "Wall setpoint adopted"],
  sync_error: [
    "Sollwert-Synchronisation gestört",
    "Setpoint synchronization fault",
  ],
  zone_saved: ["Zone gespeichert", "Zone saved"],
  zone_removed: ["Zone entfernt", "Zone removed"],
  setpoint_requested: ["Sollwert angefordert", "Setpoint requested"],
  wall_setpoint_changed: [
    "Sollwert am Wandgerät geändert",
    "Wall setpoint changed",
  ],
  zone_enabled: ["Zone eingeschaltet", "Zone enabled"],
  zone_disabled: ["Zone ausgeschaltet", "Zone disabled"],
  summer_on: ["Sommerbetrieb aktiviert", "Summer mode enabled"],
  summer_off: ["Sommerbetrieb deaktiviert", "Summer mode disabled"],
  notification_delivery_failed: [
    "Benachrichtigung fehlgeschlagen",
    "Notification failed",
  ],
  test_notification: ["Testmeldung angefordert", "Test notification requested"],
  timer_24h: ["24-Stunden-Timer", "24-hour timer"],
  timer_renewal: [
    "Verlängerung ohne Relaisimpuls",
    "Renewal without relay impulse",
  ],
  st1820_offset_display: [
    "ST1820-Offset und Display",
    "ST1820 offset and display",
  ],
  restart: ["Wiederanlauf nach Neustart", "Restart recovery"],
  user_confirmed: ["Durch Anwendertest bestätigt", "Confirmed by user testing"],
  bench_verified: ["Am Testaufbau geprüft", "Verified on the reference setup"],
  notification: ["Benachrichtigung", "Notification"],
  recovery: ["Störung behoben", "Issue resolved"],
};
export function label(value, lang = "de") {
  return REASONS[value]?.[lang === "en" ? 1 : 0] ?? String(value ?? "—");
}

export const TEXT = {
  de: {
    sourceKind: "Raumgerät / Haupttemperaturquelle",
    source_st1820: "ST1820 mit Geräteabgleich",
    source_climate: "Anderes HA-Thermostat",
    source_sensor: "Temperatursensor ohne Wandthermostat",
    temperatureSensor: "Temperatursensor",
    humiditySensor: "Luftfeuchtigkeitssensor (optional)",
    optionalHumidity: "Keiner / Luftfeuchte des Raumgeräts verwenden",
    genericThermostat: "HA-Thermostat",
    genericSync: "Sollwert mit diesem Thermostat synchronisieren",
    primaryReading: "Messwert der Hauptquelle",
    primaryManual: "Hauptquelle mit manuellem Offset",
    sourceMaxAge: "Max. Alter der Hauptsensor-/Feuchtemeldung (min)",
    sensorHelp:
      "Kein ST1820 erforderlich. Den Sollwert stellst du in HeatZone ein. Ein Batteriesensor kann zwischen Meldungen schlafen; sein Messwertalter ist einstellbar. Es werden keine Sollwerte oder Offsets an den Sensor geschrieben.",
    softwareOffsetHelp:
      "Bei anderen Quellen wirkt der Offset ausschließlich in HeatZone. Es wird keine Gerätekalibrierung verändert.",
    ventilation: "Lüftungserkennung",
    ventDuration: "Dauer seit vermutetem Lüftungsbeginn",
    ventAbsolute: "Absolute Luftfeuchte (für Erkennung)",
    ventSampleAge: "Alter der letzten Erkennungsmessung",
    ventPauseRemaining: "Maximale Heizpause verbleibend",
    ventPaused: "Heizpause bestätigt",
    ventHelp:
      "Erkennt ein mögliches Lüftungssignal, keine tatsächliche Fensterposition. Standard: 0,8 °C Abfall und möglichst 0,5 g/m³ weniger absolute Feuchte innerhalb 10 Minuten; ohne Feuchtebestätigung 1,5 °C. Die automatische Heizpause ist AUS. Sie verändert weder den Sollwert noch den EIN/AUS-Schalter der Zone und ist zeitlich begrenzt. Speichern übernimmt deine Änderungen.",
    ventBatteryHelp:
      "Es zählen neue Messmeldungen, nicht bloß wiederholte HA-Abfragen. Bei Batteriesensoren können Erkennung und Erinnerungen verspätet sein oder ausbleiben. Zeiten beginnen bei der vermuteten Erkennung, nicht beim tatsächlichen Fensteröffnen. Globale Benachrichtigungseinstellungen gelten weiterhin.",
    ventAdvanced: "Erkennungsparameter und weitere Zeiten",
    ventReset: "Lüftungs-Standardwerte wiederherstellen",
    vent_enabled: "Lüftungserkennung für diese Zone aktivieren",
    vent_auto_pause: "Heizung bei vermutetem Lüften automatisch unterbrechen",
    vent_notifications: "Lüftungshinweise senden",
    vent_reminder_enabled: "Zusätzliche Schließerinnerung senden",
    vent_use_humidity: "Absolute Luftfeuchte zur Bestätigung verwenden",
    vent_window_seconds: "Vergleichszeitraum (min)",
    vent_temperature_drop: "Temperaturabfall mit Feuchtebestätigung (°C)",
    vent_humidity_drop: "Abfall der absoluten Luftfeuchte (g/m³)",
    vent_temperature_only_drop: "Temperaturabfall ohne Feuchtebestätigung (°C)",
    vent_confirm_seconds: "Bestätigungszeit des Signals (min)",
    vent_recovery_rise: "Temperaturerholung zum Beenden (°C)",
    vent_recovery_seconds: "Bestätigungszeit der Erholung (min)",
    vent_notify_after: "Erster Hinweis nach Erkennung (min)",
    vent_remind_after: "Fenster-prüfen-Erinnerung nach Erkennung (min)",
    vent_repeat_seconds: "Erinnerung wiederholen alle (min; 0 = nie)",
    vent_max_sample_age: "Max. Messwertalter für Erkennung/Hinweise (min)",
    vent_pair_skew: "Max. Zeitabstand Temperatur/Feuchte (min)",
    vent_max_pause: "Maximale automatische Heizpause (min)",
    vent_status_disabled: "Erkennung ausgeschaltet",
    vent_status_learning: "Warte auf Vergleichsmessungen",
    vent_status_pending: "Lüftungssignal wird geprüft",
    vent_status_airing: "Lüften vermutet",
    vent_status_idle: "Kein aktuelles Lüftungssignal",
    vent_status_stale: "Messungen für Lüftungserkennung fehlen / zu alt",
    overview: "Übersicht",
    zones: "Heizzonen",
    live: "Live-Monitor",
    history: "Verläufe",
    notifications: "Benachrichtigungen",
    help: "Dokumentation",
    add: "Zone hinzufügen",
    edit: "Bearbeiten",
    remove: "Entfernen",
    cancel: "Abbrechen",
    back: "Zurück",
    next: "Weiter",
    save: "Speichern",
    close: "Schließen",
    simulation: "Simulation",
    monitor: "Nur Überwachung",
    control: "Aktive Regelung",
    controlNotice:
      "Aktive Regelung · Zugeordnete Aktoren und bei aktiviertem Abgleich die Raumthermostate werden angesteuert. Ausgang und lokale Heizfreigabe werden zurückgelesen. Dokumentierter Prüfstand unter Dokumentation.",
    deviceOffset: "ST1820-Geräteoffset",
    calibration: "Display-Korrektur",
    execution: "Geräterückmeldung",
    summer: "Sommerbetrieb",
    empty: "Deine erste Heizzone",
    emptyText:
      "Starte den Assistenten. Es sind keine Zonen, Geräte oder persönlichen Werte voreingestellt.",
    simNotice:
      "Simulation · Temperatur und Aktor sind virtuell. In Home Assistant kannst du echte Fensterkontakte mitlesen. Schaltbefehle und Push-Nachrichten bleiben simuliert.",
    monitorNotice:
      "Überwachung · Reale Geräte werden ausschließlich gelesen. Für Gerätesteuerung ist die Betriebsart Aktive Regelung erforderlich.",
    open: "Offen",
    closed: "Geschlossen",
    target: "Solltemperatur",
    actual: "Regeltemperatur",
    source: "Temperaturquelle",
    relay: "Relais",
    on: "EIN",
    off: "AUS",
    zonePower: "Zone ein- oder ausschalten",
    switching: "Schaltet …",
    temperature: "Temperatur",
    wizard: "Einrichtungsassistent",
    name: "Name",
    group: "Etage / Gruppe (optional)",
    hardware: "Hardware",
    regulation: "Regelung",
    review: "Prüfung",
    zone: "Zone",
    polarity: "Stellantrieb",
    thermostat: "ST1820",
    actuator: "Schaltaktor",
    localTimeout: "Abschaltung bei HA-Ausfall",
    timeoutNone: "Keine unterstützte Geräte-Abschaltung",
    timeoutPending: "Geräte-Timer unterstützt; aktuell nicht aktiv",
    timeoutConfirmed: "Timer im Gerät bestätigt",
    timeoutSimulated: "Simulierter Geräte-Timer",
    timeoutUnknown: "Noch nicht bekannt",
    actorGenericHelp:
      "Dieser Aktor wird über Home Assistant geschaltet. Eine automatische Abschaltung im Gerät wird nicht eingerichtet. Bei HA- oder Verbindungs-Ausfall kann das Ventil im letzten Zustand bleiben. Leistungsmessung ist optional.",
    actorShellyHelp:
      "Shelly-RPC-Ausgang: Schalt-Timer und persistenter Rückstelltimer werden im Gerät geprüft. Nach einem Software-Neustart beginnt die volle Freigabedauer erneut. Eine Leistungsmessung ist nicht erforderlich.",
    select: "Bitte auswählen",
    virtualHardware:
      "Virtuelle Temperaturquelle und virtueller Aktor. Deine realen Geräte bleiben unberührt.",
    manual: "ST1820 mit manuellem Offset",
    references: "Externe Referenzsensoren",
    offset: "Zusätzlicher Offset (°C)",
    fallbackOffset: "Manueller Rückfalloffset (°C)",
    refCount: "Anzahl virtueller Referenzsensoren",
    refSelect: "Referenzsensoren auswählen",
    refHelp:
      "Bei Sensorausfällen werden verbleibende Referenzen verwendet. Fallen alle aus, übernimmt die Hauptquelle mit Rückfalloffset. Ein Alarm entsteht erst ohne gültige Temperatur.",
    offsetHelp:
      "Zusätzliche Korrektur zur gespeicherten ST1820-Basis. Aktive Regelung gleicht den Geräteoffset im unterstützten Bereich ab. Manuelle Änderungen warten nicht auf die 15-Minuten-Frist; eine neue Temperaturmeldung kann noch ausstehen.",
    minOn: "Mindestöffnungszeit (min)",
    minOff: "Mindestschließzeit (min)",
    cold: "Einschaltdifferenz (°C)",
    hot: "Ausschaltdifferenz (°C)",
    smoothing: "Glättungszeit (min; 0 = aus)",
    maxAge: "Max. Alter externer Sensormeldungen (min)",
    minTarget: "Minimaler Sollwert (°C)",
    maxTarget: "Maximaler Sollwert (°C)",
    step: "Sollwertschritt (°C)",
    lease: "Heizfreigabe (h)",
    renew: "Freigabe erneuern alle (min)",
    checkText:
      "Die Zone wird in der gewählten Betriebsart angelegt. Aktive Regelung steuert die ausgewählten Geräte; Simulation und Überwachung schalten keine Geräte. Der dokumentierte Prüfstand ersetzt nicht den Test deiner eigenen Installation.",
    controlSetup:
      "Der Schaltaktor wird über seine vorhandene Integration gesteuert. Bei Shelly-RPC-Ausgängen werden Startzustand, Eingang und lokaler Timer eingerichtet. Der ST1820 kann Sollwert-/Offsetbefehle und einen eigenen Kalibrierungs-Basiseintrag erhalten.",
    softwareReady: "Softwareprüfung bereit",
    hardwareChecks: "Dokumentierter Hardware-Prüfstand",
    create: "Zone anlegen",
    required: "Bitte alle Pflichtfelder gültig ausfüllen.",
    input: "Gerätewerte simulieren",
    wall: "ST1820-Messwert",
    humidity: "Luftfeuchtigkeit (%)",
    humidityHistory: "Luftfeuchtigkeit",
    heatingHistory: "Heizphasen",
    heatingTrack: "Heizen",
    heatingOn: "Ventil offen",
    heatingOff: "Ventil geschlossen",
    heatingUnknown: "Zustand unbekannt",
    heatingHistoryHelp:
      "Die Spur unter den Kurven zeigt den Ventilzustand: farbig offen, grau geschlossen, gestrichelt unbekannt. Sie misst keinen tatsächlichen Wärmestrom.",
    wallTarget: "Sollwert am Wandgerät",
    online: "Temperaturquelle erreichbar",
    actorOnline: "Aktor erreichbar",
    unavailable: "Ausfall",
    reference: "Referenzsensor",
    pause: "HA-Ausfall simulieren",
    resume: "HA wiederherstellen",
    advance: "Zeit vorspulen",
    plusMinute: "+1 Minute",
    plusHour: "+1 Stunde",
    plusDay: "+24 Stunden",
    elapsed: "Simulationszeit",
    paused: "Regelung pausiert; lokale Abschalttimer laufen weiter.",
    status: "Status",
    remaining: "Heizfreigabe verbleibend",
    lock: "Schaltsperre verbleibend",
    sync: "Sollwert-Synchronisation",
    pendingTarget: "Angefordert, Bestätigung ausstehend",
    failedTarget: "Nicht bestätigte Anforderung",
    events: "Ereignisse",
    noEvents: "Noch keine Ereignisse.",
    allZones: "Alle Zonen",
    scopeHelp:
      "Keine Zonenauswahl = alle Zonen. Regeln zur Heizfreigabe gelten nur, wenn beim Fehler eine Freigabe aktiv war.",
    clock: "Zeitbezug",
    faultClock: "Seit Beginn der Störung",
    leaseClock: "Seit letzter Heizfreigabe",
    mean: "Referenzmittelwert",
    power: "Leistungsaufnahme der Antriebe",
    cycles: "Öffnungszyklen",
    hours: "Öffnungsdauer",
    filtered: "Geglättete Temperatur",
    notificationText:
      "Regeln sind vollständig bearbeitbar. Das Abschalten der Meldungen verändert weder Regelung noch Watchdog.",
    enabled: "Benachrichtigungen aktiv",
    recovery: "Entwarnung senden",
    destinations: "Empfänger",
    persistent:
      "HA-interne Meldungen sind automatisch enthalten. Weitere vorhandene notify-Ziele können ausgewählt werden.",
    rule: "Regel",
    after: "Nach (min)",
    issues: "Auslöser",
    addRule: "Regel hinzufügen",
    test: "Testmeldung",
    testHint:
      "In der Simulation erscheint die Testmeldung nur im Ereignisprotokoll.",
    fault: "Störung",
    info: "Information",
    ruleName: "Bezeichnung",
    deleted: "Entfernen",
    saveNotifications: "Benachrichtigungen speichern",
    noHistory:
      "Für eine Kurve werden mindestens zwei Messpunkte benötigt. In der Simulation kannst du Werte ändern und Zeit vorspulen.",
    recent: "Aktueller Verlauf seit dem Start",
    period: "Zeitraum",
    period_1h: "Letzte Stunde",
    period_12h: "Letzte 12 Stunden",
    period_24h: "Letzte 24 Stunden",
    period_7d: "Letzte 7 Tage",
    period_today: "Kalendertag",
    period_week: "Kalenderwoche",
    period_30d: "Letzte 30 Tage",
    period_month: "Kalendermonat",
    period_custom: "Eigener Zeitraum",
    previousPeriod: "Vorheriger Zeitraum",
    nextPeriod: "Nächster Zeitraum",
    refreshHistory: "Aktualisieren",
    zoomIn: "Zeitachse vergrößern",
    zoomControls: "Diagrammzoom",
    zoomOut: "Zeitachse verkleinern",
    zoomReset: "Ganzer Zeitraum",
    zoomLeft: "Ausschnitt nach links verschieben",
    zoomRight: "Ausschnitt nach rechts verschieben",
    smoothCurves: "Weiche Linien",
    curveHelp:
      "Weiche Linien verbinden die Messpunkte ohne Mittelwertbildung oder zusätzliche Verzögerung der Regelung. Der Tooltip zeigt die gespeicherten Werte. + und − zoomen die Zeitachse; die Pfeile verschieben den Ausschnitt.",
    historyFrom: "Von",
    historyTo: "Bis",
    chartHelp:
      "Werte mit der Maus, per Antippen oder mit den Pfeiltasten anzeigen.",
    historyRangeInvalid:
      "Bitte einen gültigen Zeitraum bis jetzt mit höchstens 93 Tagen auswählen.",
    historyUnavailable:
      "HA-Verlauf ist nicht verfügbar. History/Recorder und die Aufzeichnung dieser Entitäten prüfen.",
    recorder:
      "Echte Verläufe stammen aus dem vorhandenen HA-Recorder. Sichtbar sind nur gespeicherte, noch aufbewahrte Daten; 30 Tage Auswahl verlängert die Aufbewahrung nicht. Die Simulation zeigt nur ihre Sitzung. Kalender und Uhrzeiten verwenden die lokale Browserzeit.",
    hardwareCheckScope:
      "Projektprüfungen am Referenzaufbau, Stand 02.12.2026: 24h-Timer und ST1820-Offset/Display durch Anwendertest bestätigt; Timerverlängerung am Gen4 und 1PM Gen3 sowie HA- und 1PM-Gen3-Software-Neustart geprüft. Kein automatischer Prüfnachweis für deine Installation. Stromausfall und Firmware-Update bleiben separate Tests.",
    docsText:
      "Simulation, passive Überwachung und aktive Regelung sind getrennte Betriebsarten. Jede Einrichtung beginnt ohne persönliche Vorgaben. Schaltaktoren verwenden ihre vorhandene HA-Integration; unterstützte Shelly-Ausgänge nutzen zusätzlich lokale Geräte-Timer. Kurze reale Timer-/Neustarttests am Gen4 sind bestanden. Die Hardwareabnahme jeder Installation bleibt separat.",
    safetyText:
      "60/30 Minuten bleiben Versuchswerte für normale Regelwechsel. Sommerbetrieb und Ausschalten schließen sofort. Ohne gültige Regeltemperatur wird eine vorhandene lokale Heizfreigabe nicht erneuert. Beim Shelly-Software-Neustart beginnt der persistente Timer mit voller Freigabedauer erneut; die alte Restzeit bleibt nicht erhalten. Ohne unterstützten Geräte-Timer kann der letzte Schaltzustand bei HA-Ausfall bestehen bleiben.",
    syncText:
      "Sollwerte werden nach Wandgerät-Rückmeldung übernommen. Offline-Befehle werden nicht vorgemerkt. Der Offsetabgleich verwendet eine gespeicherte Basis, damit Korrekturen nicht erneut aufaddiert werden. Nach Neustart wird zuerst der aktuelle Wand-Sollwert übernommen.",
    export: "Konfiguration herunterladen",
    exportNote:
      "Der Export enthält Zonennamen und Gerätezuordnungen. Er wird ausschließlich lokal heruntergeladen.",
    errors: "Fehler",
    connectionError:
      "Verbindung fehlgeschlagen. Die vorhandene Anzeige kann veraltet sein.",
    retry: "Erneut versuchen",
    loading: "HeatZone Pilot wird geladen …",
    editDisabled:
      "Schalte die Zone vor dem Bearbeiten oder Entfernen aus und warte auf die bestätigte Schließung.",
    failed: "Aktion fehlgeschlagen",
    removeConfirm:
      "Zone wirklich entfernen? Die Konfiguration wird gelöscht; Geräte werden nicht verändert.",
    changed:
      "Die Konfiguration wurde zwischenzeitlich verändert. Bitte schließen und erneut öffnen.",
    monitorDelete:
      "Die Zuordnung wird entfernt; reale Ausgänge bleiben unverändert.",
  },
  en: {
    sourceKind: "Room device / primary temperature source",
    source_st1820: "ST1820 with device calibration",
    source_climate: "Other HA thermostat",
    source_sensor: "Temperature sensor without wall thermostat",
    temperatureSensor: "Temperature sensor",
    humiditySensor: "Humidity sensor (optional)",
    optionalHumidity: "None / use room-device humidity",
    genericThermostat: "HA thermostat",
    genericSync: "Synchronize the setpoint with this thermostat",
    primaryReading: "Primary source reading",
    primaryManual: "Primary source with manual offset",
    sourceMaxAge: "Maximum primary/humidity report age (min)",
    sensorHelp:
      "No ST1820 required. Set the target in HeatZone. A battery sensor may sleep between reports; its maximum report age is adjustable. No target or offset commands are written to the sensor.",
    softwareOffsetHelp:
      "For other sources, the offset only changes HeatZone's control reading. Device calibration is not modified.",
    ventilation: "Airing detection",
    ventDuration: "Time since inferred airing start",
    ventAbsolute: "Absolute humidity (for inference)",
    ventSampleAge: "Age of last inference measurement",
    ventPauseRemaining: "Maximum heating pause remaining",
    ventPaused: "Heating pause confirmed",
    ventHelp:
      "Infers a possible airing signal, not a physical window position. Defaults: a 0.8 °C drop corroborated where possible by a 0.5 g/m³ absolute humidity drop within 10 minutes; 1.5 °C without humidity corroboration. Automatic heating pause is OFF. It does not change the target or the zone's ON/OFF preference and has a maximum duration. Save applies changes.",
    ventBatteryHelp:
      "Only new reports count as observations, not repeated HA polling. Battery sensors may delay or miss detection and reminders. Timers start at inferred detection, not actual window opening. Global notification settings still apply.",
    ventAdvanced: "Detection parameters and further timings",
    ventReset: "Restore airing defaults",
    vent_enabled: "Enable airing detection for this zone",
    vent_auto_pause: "Automatically pause heating when airing is inferred",
    vent_notifications: "Send airing notices",
    vent_reminder_enabled: "Send an additional window-check reminder",
    vent_use_humidity: "Use absolute humidity for corroboration",
    vent_window_seconds: "Comparison window (min)",
    vent_temperature_drop: "Temperature drop with humidity corroboration (°C)",
    vent_humidity_drop: "Absolute humidity drop (g/m³)",
    vent_temperature_only_drop:
      "Temperature drop without humidity corroboration (°C)",
    vent_confirm_seconds: "Signal confirmation time (min)",
    vent_recovery_rise: "Temperature recovery to end inference (°C)",
    vent_recovery_seconds: "Recovery confirmation time (min)",
    vent_notify_after: "First notice after detection (min)",
    vent_remind_after: "Window-check reminder after detection (min)",
    vent_repeat_seconds: "Repeat reminder every (min; 0 = never)",
    vent_max_sample_age: "Maximum report age for inference/notices (min)",
    vent_pair_skew: "Maximum temperature/humidity report skew (min)",
    vent_max_pause: "Maximum automatic heating pause (min)",
    vent_status_disabled: "Detection disabled",
    vent_status_learning: "Waiting for comparison reports",
    vent_status_pending: "Checking an airing signal",
    vent_status_airing: "Airing inferred",
    vent_status_idle: "No current airing signal",
    vent_status_stale: "Inference measurements missing / too old",
    overview: "Overview",
    zones: "Heating zones",
    live: "Live monitor",
    history: "History",
    notifications: "Notifications",
    help: "Documentation",
    add: "Add zone",
    edit: "Edit",
    remove: "Remove",
    cancel: "Cancel",
    back: "Back",
    next: "Next",
    save: "Save",
    close: "Close",
    simulation: "Simulation",
    monitor: "Monitoring only",
    control: "Active control",
    controlNotice:
      "Active control · Assigned actuators and room thermostats with synchronization enabled are controlled. Output and local heating leases are read back. See Documentation for the recorded test results.",
    deviceOffset: "ST1820 device offset",
    calibration: "Display correction",
    execution: "Device feedback",
    summer: "Summer mode",
    empty: "Your first heating zone",
    emptyText:
      "Start the wizard. No zones, devices or personal settings are preconfigured.",
    simNotice:
      "Simulation · Temperature and actuator are virtual. Home Assistant can read selected live window contacts. Device commands and push notifications stay simulated.",
    monitorNotice:
      "Monitoring · Real devices are read only. Device control requires the Active control mode.",
    open: "Open",
    closed: "Closed",
    target: "Target temperature",
    actual: "Control temperature",
    source: "Temperature source",
    relay: "Relay",
    on: "ON",
    off: "OFF",
    zonePower: "Enable or disable zone",
    switching: "Switching …",
    temperature: "Temperature",
    wizard: "Setup wizard",
    name: "Name",
    group: "Floor / group (optional)",
    hardware: "Hardware",
    regulation: "Regulation",
    review: "Review",
    zone: "Zone",
    polarity: "Actuator type",
    thermostat: "ST1820",
    actuator: "Switch actuator",
    localTimeout: "Shutdown during HA outage",
    timeoutNone: "No supported device-side timeout",
    timeoutPending: "Device timer supported; currently inactive",
    timeoutConfirmed: "Timer confirmed on device",
    timeoutSimulated: "Simulated device timer",
    timeoutUnknown: "Not yet known",
    actorGenericHelp:
      "This actuator is switched through Home Assistant. No device-side timeout is configured. During an HA or connection outage the valve may remain in its last state. Power measurement is optional.",
    actorShellyHelp:
      "Shelly RPC output: The switching timer and persistent return timer are checked on the device. A software reboot starts the full lease duration again. Power measurement is not required.",
    select: "Select",
    virtualHardware:
      "Virtual temperature source and actuator. Your real devices remain untouched.",
    manual: "ST1820 with manual offset",
    references: "External reference sensors",
    offset: "Additional offset (°C)",
    fallbackOffset: "Manual fallback offset (°C)",
    refCount: "Number of virtual reference sensors",
    refSelect: "Select reference sensors",
    refHelp:
      "Remaining reference sensors are averaged. When all fail, the primary source takes over with the fallback offset. An alarm is raised only when no valid temperature remains.",
    offsetHelp:
      "Additional correction relative to the saved ST1820 baseline. Active control synchronizes the device offset within its supported range. Manual changes bypass the 15-minute interval; a new temperature report may still be pending.",
    minOn: "Minimum open time (min)",
    minOff: "Minimum closed time (min)",
    cold: "Switch-on difference (°C)",
    hot: "Switch-off difference (°C)",
    smoothing: "Smoothing time (min; 0 = off)",
    maxAge: "Maximum external sensor report age (min)",
    minTarget: "Minimum target (°C)",
    maxTarget: "Maximum target (°C)",
    step: "Target step (°C)",
    lease: "Heating lease (h)",
    renew: "Renew lease every (min)",
    checkText:
      "The zone is created in the selected mode. Active control operates the selected devices; simulation and monitoring do not switch devices. Recorded reference tests do not replace testing your own installation.",
    controlSetup:
      "The actuator uses its existing integration. Shelly RPC outputs also configure startup state, input and local timeout. The ST1820 can receive setpoint/offset commands and a dedicated calibration baseline entry.",
    softwareReady: "Ready for software testing",
    hardwareChecks: "Recorded hardware test results",
    create: "Create zone",
    required: "Please complete all required fields with valid values.",
    input: "Simulate device values",
    wall: "ST1820 reading",
    humidity: "Humidity (%)",
    humidityHistory: "Humidity",
    heatingHistory: "Heating periods",
    heatingTrack: "Heat",
    heatingOn: "Valve open",
    heatingOff: "Valve closed",
    heatingUnknown: "State unknown",
    heatingHistoryHelp:
      "The track below the curves shows valve state: colored when open, gray when closed, dashed when unknown. It does not measure actual heat flow.",
    wallTarget: "Wall thermostat target",
    online: "Primary source online",
    actorOnline: "Actuator online",
    unavailable: "Failure",
    reference: "Reference sensor",
    pause: "Simulate HA outage",
    resume: "Restore HA",
    advance: "Advance time",
    plusMinute: "+1 minute",
    plusHour: "+1 hour",
    plusDay: "+24 hours",
    elapsed: "Simulation time",
    paused: "Controller paused; local shutdown timers keep running.",
    status: "Status",
    remaining: "Heating lease remaining",
    lock: "Switching lock remaining",
    sync: "Setpoint synchronization",
    pendingTarget: "Requested, awaiting acknowledgement",
    failedTarget: "Unconfirmed request",
    events: "Events",
    noEvents: "No events yet.",
    allZones: "All zones",
    scopeHelp:
      "No zone selection = all zones. Lease rules apply only if a heating lease was active when the fault began.",
    clock: "Time basis",
    faultClock: "Since fault started",
    leaseClock: "Since last heating lease",
    mean: "Reference average",
    power: "Actuator power consumption",
    cycles: "Opening cycles",
    hours: "Open duration",
    filtered: "Smoothed temperature",
    notificationText:
      "All rules can be edited. Disabling notifications does not affect regulation or the watchdog.",
    enabled: "Notifications enabled",
    recovery: "Send recovery message",
    destinations: "Recipients",
    persistent:
      "HA internal notifications are included automatically. Additional existing notify destinations can be selected.",
    rule: "Rule",
    after: "After (min)",
    issues: "Triggers",
    addRule: "Add rule",
    test: "Test message",
    testHint: "In simulation, the test message appears in the event log only.",
    fault: "Fault",
    info: "Information",
    ruleName: "Name",
    deleted: "Remove",
    saveNotifications: "Save notifications",
    noHistory:
      "At least two samples are needed. In simulation, change values and advance time.",
    recent: "Recent history since startup",
    period: "Period",
    period_1h: "Last hour",
    period_12h: "Last 12 hours",
    period_24h: "Last 24 hours",
    period_7d: "Last 7 days",
    period_today: "Calendar day",
    period_week: "Calendar week",
    period_30d: "Last 30 days",
    period_month: "Calendar month",
    period_custom: "Custom period",
    previousPeriod: "Previous period",
    nextPeriod: "Next period",
    refreshHistory: "Refresh",
    zoomIn: "Zoom in on time axis",
    zoomControls: "Diagram zoom",
    zoomOut: "Zoom out on time axis",
    zoomReset: "Whole period",
    zoomLeft: "Move view to the left",
    zoomRight: "Move view to the right",
    smoothCurves: "Soft lines",
    curveHelp:
      "Soft lines connect measured points without averaging or adding control delay. The tooltip shows recorded values. + and − zoom the time axis; the arrows move the view.",
    historyFrom: "From",
    historyTo: "To",
    chartHelp:
      "Inspect values with the mouse, by tapping, or using the arrow keys.",
    historyRangeInvalid:
      "Choose a valid period ending no later than now and spanning at most 93 days.",
    historyUnavailable:
      "HA history is unavailable. Check History/Recorder and recording of these entities.",
    recorder:
      "Real history comes from the existing HA Recorder and only includes retained recordings. Selecting 30 days does not extend retention. Simulation shows its current session. Calendars and times use the browser's local time zone.",
    hardwareCheckScope:
      "Project reference setup, 2 December 2026: user testing confirmed the 24h timer and ST1820 offset/display; Gen4/1PM Gen3 timer renewal and HA/1PM Gen3 software restarts were checked. This is not automatic acceptance of your installation. Power interruption and firmware updates remain separate tests.",
    docsText:
      "Simulation, monitoring and active control are separate operating modes. Setup starts without personal presets. Actuators use their existing HA integration; supported Shelly outputs also use local device timers. Short real Gen4 timer/reboot tests passed. Each installation still needs separate hardware acceptance.",
    safetyText:
      "60/30 minutes remain experimental values for normal regulation transitions. Summer mode and switching off close immediately. Without a valid control temperature, an existing device-side lease is not renewed. A Shelly software reboot restarts the persistent timer with the full lease duration; the old remaining time is not retained. Without a supported device timer, the last output state can persist during an HA outage.",
    syncText:
      "Setpoints are accepted after wall-device feedback. Offline commands are not queued. Offset synchronization uses a saved baseline to avoid adding corrections repeatedly. The current wall setpoint is adopted first after restarting.",
    export: "Download configuration",
    exportNote:
      "The export contains zone names and device assignments. The file is downloaded locally only.",
    errors: "Error",
    connectionError:
      "Connection failed. The displayed data may be out of date.",
    retry: "Retry",
    loading: "Loading HeatZone Pilot …",
    editDisabled:
      "Switch the zone off before editing or removing it and wait for confirmed closure.",
    failed: "Action failed",
    removeConfirm:
      "Remove this zone? Its configuration will be deleted; devices will not be changed.",
    changed:
      "The configuration changed in the meantime. Please close and reopen the form.",
    monitorDelete:
      "This removes the assignment; real outputs remain unchanged.",
  },
};

export function chart(samples, lang = "de", bounds = null, options = {}) {
  if (!Array.isArray(samples) || samples.length < 2) return "";
  const values = samples
    .flatMap((s) => [s.temperature, s.target, s.wall, s.filtered, s.compare])
    .filter((v) => typeof v === "number" && Number.isFinite(v));
  if (
    !values.length &&
    !samples.some(
      (s) => validHumidity(s.humidity) || typeof s.opened === "boolean",
    )
  )
    return "";
  const low = values.length
      ? Math.floor(values.reduce((a, b) => Math.min(a, b)) - 0.5)
      : 0,
    high = values.length
      ? Math.ceil(values.reduce((a, b) => Math.max(a, b)) + 0.5)
      : 1;
  const t0 = bounds?.start ?? samples[0].time,
    span = Math.max(1, (bounds?.end ?? samples.at(-1).time) - t0);
  const {
    width,
    height,
    left,
    right,
    top,
    bottom,
    heatingTop,
    heatingBottom,
    timeY,
  } = CHART_LAYOUT;
  const x = (t) => left + ((right - left) * (t - t0)) / span;
  const y = (v) =>
    bottom - ((bottom - top) * (v - low)) / Math.max(1, high - low);
  const rhY = (v) => bottom - ((bottom - top) * v) / 100;
  const path = (key) => {
    if (key !== "target")
      return curvePath(
        samples.map((s) => {
          const value = s[key];
          return typeof value === "number" &&
            Number.isFinite(value) &&
            (key !== "humidity" || validHumidity(value))
            ? { x: x(s.time), y: key === "humidity" ? rhY(value) : y(value) }
            : null;
        }),
        options.smooth !== false,
      );
    let pen = false;
    return samples
      .map((s) => {
        const v = s[key];
        if (
          typeof v !== "number" ||
          !Number.isFinite(v) ||
          (key === "humidity" && !validHumidity(v))
        ) {
          pen = false;
          return "";
        }
        const yy = key === "humidity" ? rhY(v) : y(v);
        const part =
          pen && key === "target"
            ? `H${x(s.time).toFixed(1)} V${yy.toFixed(1)}`
            : `${pen ? "L" : "M"}${x(s.time).toFixed(1)},${yy.toFixed(1)}`;
        pen = true;
        return part;
      })
      .join(" ");
  };
  const ticks = Array.from({ length: 5 }, (_, i) => {
    const v = low + ((high - low) * i) / 4;
    const yy = rhY(i * 25);
    return `<line x1="${left}" x2="${right}" y1="${yy}" y2="${yy}" stroke="currentColor" opacity=".12"/>${values.length ? `<text x="${left - 8}" y="${yy + 4}" text-anchor="end">${v.toFixed(1)}°</text>` : ""}<text x="${right + 8}" y="${yy + 4}" fill="var(--hz-humidity, #168b83)">${i * 25} %</text>`;
  }).join("");
  const timeTicks = Array.from({ length: 5 }, (_, i) => {
    const time = t0 + (span * i) / 4;
    const text = bounds
      ? new Date(time * 1000).toLocaleString(
          lang,
          span > 86400
            ? {
                day: "2-digit",
                month: "2-digit",
                hour: "2-digit",
                minute: "2-digit",
              }
            : { hour: "2-digit", minute: "2-digit" },
        )
      : duration(time - t0);
    return `<text x="${x(time)}" y="${timeY}" text-anchor="${i === 0 ? "start" : i === 4 ? "end" : "middle"}">${esc(text)}</text>`;
  }).join("");
  const bands = ["airing", "fault", "blocked"]
    .map((key) =>
      heatingIntervals(
        samples.map((s) => ({
          time: s.time,
          opened: key === "blocked" ? s.blocked > 0 : s[key] === true,
        })),
        t0,
        t0 + span,
      )
        .filter((i) => i.opened)
        .map(
          (i) =>
            `<rect data-band="${key}" x="${x(i.start)}" width="${x(i.end) - x(i.start)}" y="${top}" height="${bottom - top}" fill="var(--hz-${key})" opacity=".17"/>`,
        )
        .join(""),
    )
    .join("");
  const heating = heatingIntervals(samples, t0, t0 + span)
    .map((interval) => {
      const state =
        interval.opened === true
          ? "on"
          : interval.opened === false
            ? "off"
            : "unknown";
      return `<rect data-heating-state="${state}" x="${x(interval.start)}" y="${heatingTop}" width="${x(interval.end) - x(interval.start)}" height="${heatingBottom - heatingTop}" ${state === "unknown" ? 'fill="none" stroke="var(--hz-wall, #8a94a6)" stroke-dasharray="2 3"' : `fill="var(--hz-${state === "on" ? "target, #c68a27" : "wall, #8a94a6"})"${state === "off" ? ' opacity=".4"' : ""}`}/>`;
    })
    .join("");
  return `<svg viewBox="0 0 ${width} ${height}" data-low="${low}" data-high="${high}" role="img" aria-label="${lang === "en" ? "Temperature, humidity and heating history" : "Temperatur-, Luftfeuchtigkeits- und Heizverlauf"}">
    ${bands}<g fill="currentColor" font-size="11">${ticks}${timeTicks}</g>
    <g data-series="heating" aria-label="${esc(TEXT[lang].heatingHistory)}"><text x="${left - 7}" y="${heatingBottom - 2}" text-anchor="end" fill="currentColor" font-size="10">${esc(TEXT[lang].heatingTrack)}</text>${heating}</g>
    <path data-series="wall" d="${path("wall")}" class="history-line" fill="none" stroke="var(--hz-wall, #8a94a6)" stroke-width="1.25" opacity=".55"/>
    <path data-series="target" d="${path("target")}" class="history-line" fill="none" stroke="var(--hz-target, #c68a27)" stroke-width="1.75" stroke-dasharray="6 5"/>
    <path data-series="temperature" d="${path("temperature")}" class="history-line" fill="none" stroke="var(--primary-color, #4d70e8)" stroke-width="2.25"/>
    ${["filtered", "compare"].map((k) => `<path data-series="${k}" d="${path(k)}" class="history-line" fill="none" stroke="var(--hz-${k})" stroke-width="1.8"/>`).join("")}
 <path data-series="humidity" d="${path("humidity")}" class="history-line" fill="none" stroke="var(--hz-humidity, #168b83)" stroke-width="1.75"/>
    ${HISTORY_SERIES.map((key) => `<circle data-point="${key}" r="4" fill="var(--${key === "temperature" ? "primary-color" : `hz-${key}`})" stroke="var(--card-background-color, #fff)" stroke-width="2" style="display:none"/>`).join("")}
  </svg>`;
}
