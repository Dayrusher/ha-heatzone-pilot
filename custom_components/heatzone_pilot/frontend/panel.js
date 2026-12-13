import {
  esc,
  temperature,
  humidity,
  validHumidity,
  duration,
  label,
  TEXT,
  chart,
  errorText,
} from "./model.js";
import {
  HISTORY_PERIODS,
  HISTORY_SERIES,
  CHART_LAYOUT,
  historyRange,
  mergeHistory,
  nearestSample,
  reduceHistory,
  clipHistory,
  zoomHistory,
  panHistory,
} from "./history.js";
import { VENTILATION_DEFAULTS, VENTILATION_FIELDS } from "./ventilation.js";

import {
  periodStats,
  miniPath,
  historyCsv,
  withComparison,
  copyZone,
  bindZoom,
} from "./insights.js";

// Inline the project artwork so the header works offline and under the simulator CSP.
const BRAND_ICON = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><title>HeatZone Pilot</title><polygon fill="#5269bb" points="2,108 128,2 254,108 226,108 226,254 30,254 30,108"/><g fill="none" stroke="#ffc078" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"><polyline points="86,220 77,198 91,175 81,150"/><polyline points="130,220 121,198 135,175 125,150"/><polyline points="174,220 165,198 179,175 169,150"/></g></svg>`;
const ISSUE_TYPES = [
  "reference_partial",
  "reference_fallback",
  "no_temperature",
  "actuator_unavailable",
  "sync_error",
];
const DEFAULTS = {
  contacts: [],
  contact_pause: false,
  valve_protection: false,
  contact_delay: 600,
  frost: false,
  frost_target: 8,
  name: "",
  group: "",
  thermostat: "",
  source_kind: "st1820",
  temperature_sensor: "",
  humidity_sensor: "",
  source_max_age: 10800,
  sync_target: true,
  ventilation: structuredClone(VENTILATION_DEFAULTS),
  actuator: "",
  references: [],
  polarity: "NC",
  temperature_mode: "manual",
  manual_offset: 0,
  fallback_offset: 0,
  min_on: 3600,
  min_off: 1800,
  cold_tolerance: 0.3,
  hot_tolerance: 0.2,
  smoothing: 600,
  max_age: 1800,
  min_target: 5,
  max_target: 30,
  target_step: 0.5,
  lease_seconds: 86400,
  renew_seconds: 300,
};
const SCALE = {
  contact_delay: 60,
  min_on: 60,
  min_off: 60,
  smoothing: 60,
  max_age: 60,
  source_max_age: 60,
  lease_seconds: 3600,
  renew_seconds: 60,
};
const newId = () =>
  globalThis.crypto?.randomUUID?.().replaceAll("-", "") ??
  `z${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;

export class HeatZonePilotPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._lang = "de";
    this._page = "overview";
    this._state = null;
    this._dialog = null;
    this._error = "";
    this._busy = false;
    this._selected = "";
    this._historyPeriod = "24h";
    this._historyOffset = 0;
    this._historySequence = 0;
    this._historyData = null;
    this._historyLoading = "";
    this._historyCustom = {};
    this._historyZoom = null;
    this._smoothCurves = true;
    bindZoom(this.shadowRoot, (factor, ratio) => {
      const p = this._plot;
      if (!p?.samples?.length || this._page !== "history" || this._dialog)
        return false;
      const x = Math.min(
        1,
        Math.max(
          0,
          (ratio * CHART_LAYOUT.width - CHART_LAYOUT.left) /
            (CHART_LAYOUT.right - CHART_LAYOUT.left),
        ),
      );
      const view = zoomHistory(
        p,
        this._historyBase,
        factor,
        p.start + x * (p.end - p.start),
      );
      if (!view || view.end - view.start === p.end - p.start) return false;
      this._historyZoom = { ...view, key: this._historyKey() };
      this._chartActive = false;
      this._render();
      return true;
    });
    this.shadowRoot.addEventListener("pointermove", (e) =>
      this._chartPointer(e),
    );
    this.shadowRoot.addEventListener("pointerdown", (e) =>
      this._chartPointer(e),
    );
    this.shadowRoot.addEventListener("pointerout", (e) => {
      if (
        e.target.closest?.(".history-chart") &&
        !e.relatedTarget?.closest?.(".history-chart")
      )
        this._hideChartPoint();
    });
    this.shadowRoot.addEventListener("click", (e) => this._click(e));
    this.shadowRoot.addEventListener("change", (e) => {
      if (
        this._dialog?.kind === "wizard" &&
        this._dialog.step === 1 &&
        ["source_kind", "thermostat"].includes(e.target.name)
      ) {
        this._collectWizard(false);
        this._render();
        return;
      }
      if (e.target.name === "contacts" && e.target.checked) {
        const virtual = e.target.value === "binary_sensor.virtual";
        for (const field of this.shadowRoot.querySelectorAll(
          'input[name="contacts"]',
        ))
          if ((field.value === "binary_sensor.virtual") !== virtual)
            field.checked = false;
        if (virtual) {
          const input = this.shadowRoot.querySelector('[name="contact_id"]');
          if (input) input.value = "";
        }
      }
      if (e.target.name === "importFile") {
        this._preview(e.target.files?.[0]);
        return;
      }
      if (e.target.name === "comparison") {
        this._compare = e.target.value;
        this._historyZoom = null;
        this._render();
        this._loadHistory(true);
        return;
      }
      if (e.target.name === "language") {
        this._lang = e.target.value;
        this._render();
      }
      if (e.target.name === "selectedZone") {
        this._historyZoom = null;
        this._chartActive = false;
        this._selected = e.target.value;
        if (this._selected === this._compare) this._compare = "";
        this._render();
        if (this._page === "history") this._loadHistory(true);
      }
      if (e.target.name === "historyPeriod") {
        this._historyZoom = null;
        this._chartActive = false;
        this._historyPeriod = e.target.value;
        this._historyOffset = 0;
        this._render();
        this._loadHistory(true);
      }
      if (e.target.name === "smoothCurves") {
        this._smoothCurves = e.target.checked;
        this._render();
      }
      if (e.target.name === "historyStart" || e.target.name === "historyEnd") {
        this._historyZoom = null;
        this._chartActive = false;
        this._historyCustom[
          e.target.name === "historyStart" ? "start" : "end"
        ] = e.target.value;
        this._loadHistory(true);
      }
    });
    this.shadowRoot.addEventListener("submit", (e) => {
      e.preventDefault();
    });
    this.shadowRoot.addEventListener("keydown", (e) => {
      if (
        e.target.matches?.(".history-chart") &&
        ["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)
      ) {
        e.preventDefault();
        const last = (this._plot?.samples.length ?? 0) - 1;
        const index =
          e.key === "Home"
            ? 0
            : e.key === "End"
              ? last
              : (this._chartIndex ?? 0) + (e.key === "ArrowLeft" ? -1 : 1);
        this._showChartPoint(Math.max(0, Math.min(last, index)));
      }
      if (e.key === "Escape" && this._dialog) this._close();
      else if (e.key === "Escape") this._hideChartPoint();
      if (e.key === "Tab" && this._dialog) {
        const elements = [
          ...this.shadowRoot.querySelectorAll(
            ".dialog button:not(:disabled), .dialog input:not(:disabled), .dialog select:not(:disabled)",
          ),
        ];
        const first = elements[0],
          last = elements.at(-1),
          active = this.shadowRoot.activeElement;
        if (e.shiftKey && (active === first || !elements.includes(active))) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && active === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    });
  }
  set hass(value) {
    this._hass = value;
    if (this.isConnected) this._subscribe();
    if (!this._languageSet) {
      this._lang = value?.language?.startsWith("en") ? "en" : "de";
      this._languageSet = true;
    }
    if (this.isConnected && !this._state && !this._busy) this._refresh();
  }
  get hass() {
    return this._hass;
  }
  connectedCallback() {
    this._render();
    this._subscribe();
    this._timer = setInterval(() => this._background(), 60000);
    this._clock = setInterval(() => {
      if (this._state?.simulation) return;
      for (const e of this.shadowRoot.querySelectorAll("[data-until]"))
        e.textContent = duration(
          Math.max(0, Number(e.dataset.until) - Date.now() / 1000),
        );
    }, 1000);
    if (this._hass && !this._state) this._refresh();
  }
  _background() {
    if (
      !this.isConnected ||
      this._busy ||
      this._dialog ||
      this.shadowRoot.querySelector("details.tools[open]")
    )
      return;
    this._refresh();
  }
  _subscribe() {
    const connection = this._hass?.connection;
    if (!connection?.subscribeMessage || connection === this._subscription)
      return;
    this._unsubscribe?.();
    this._unsubscribe = null;
    this._subscription = connection;
    connection
      .subscribeMessage(
        () => {
          clearTimeout(this._debounce);
          this._debounce = setTimeout(() => this._background(), 250);
        },
        { type: "heatzone_pilot/subscribe" },
      )
      .then((stop) => {
        if (this._subscription === connection && this.isConnected)
          this._unsubscribe = stop;
        else stop();
      })
      .catch(() => {
        /* The minute refresh also works on older servers. */
      });
  }
  disconnectedCallback() {
    clearInterval(this._clock);
    clearTimeout(this._debounce);
    this._unsubscribe?.();
    this._unsubscribe = null;
    this._subscription = null;
    clearInterval(this._timer);
    this._clearError();
    this._historySequence++;
  }
  _clearError() {
    clearTimeout(this._errorTimer);
    this._errorTimer = null;
    this._errorUntil = 0;
    this._error = "";
  }
  _showError(message, timeout = 0) {
    this._clearError();
    this._error = message;
    if (timeout) {
      this._errorUntil = Date.now() + timeout;
      this._errorTimer = setTimeout(() => {
        this._clearError();
        if (this.isConnected) this._render();
      }, timeout);
    }
  }
  _tr(de, en) {
    return this._lang === "en" ? en : de;
  }
  t(key) {
    return TEXT[this._lang][key] ?? key;
  }
  l(key) {
    return label(key, this._lang);
  }
  get zone() {
    return (
      this._state?.zones.find((z) => z.config.id === this._selected) ??
      this._state?.zones[0]
    );
  }
  async _refresh() {
    if (this._hass && !this._busy) await this._request("get");
  }
  async _request(action, payload = {}, revision = this._state?.revision) {
    if (!this._hass) return false;
    this._busy = true;
    try {
      const msg = { type: "heatzone_pilot/request", action, payload };
      if (action !== "get") msg.revision = revision;
      this._state = await this._hass.callWS(msg);
      this._receivedAt = Date.now() / 1000;
      if (this._page === "overview") this._loadOverview();
      if (
        action !== "get" ||
        !this._errorUntil ||
        Date.now() >= this._errorUntil
      )
        this._clearError();
      return true;
    } catch (err) {
      const message = String(err?.message ?? err?.error?.message ?? err);
      this._showError(
        errorText(message, this._lang),
        /disable_zone_before_(?:edit|delete)/.test(message) ? 15000 : 0,
      );
      return false;
    } finally {
      this._busy = false;
      if (this.isConnected) this._render();
      if (this.isConnected && this._page === "history") this._loadHistory();
    }
  }
  _button(action, text, options = "") {
    return `<button type="button" data-action="${action}" ${options}>${esc(text)}</button>`;
  }
  _field(
    name,
    text,
    value,
    { type = "number", min, max, step = "any", required = true } = {},
  ) {
    return `<label class="field"><span>${esc(text)}</span><input name="${esc(name)}" type="${type}" value="${esc(value)}" ${required ? "required" : ""} ${min != null ? `min="${min}"` : ""} ${max != null ? `max="${max}"` : ""} ${type === "number" ? `step="${step}"` : ""} ${type === "text" ? 'maxlength="100"' : ""}></label>`;
  }
  _select(name, text, value, options, { multiple = false } = {}) {
    const values = Array.isArray(value) ? value : [value];
    return `<label class="field"><span>${esc(text)}</span><select name="${esc(name)}" ${multiple ? 'multiple size="4"' : ""}>${options.map((o) => `<option value="${esc(o.value)}" ${values.includes(o.value) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select></label>`;
  }
  _check(name, text, value) {
    return `<label class="check"><input type="checkbox" name="${esc(name)}" ${value ? "checked" : ""}>${esc(text)}</label>`;
  }
  _render() {
    if (this._page === "zones") this._page = "overview";
    const s = this._state;
    const expanded = this.shadowRoot.querySelector?.("details.mode[open]");
    this.shadowRoot.innerHTML = `<link rel="stylesheet" href="${new URL("panel.css", import.meta.url).href}">
      <header><div class="brand">${this._button("menu", "☰", 'class="menu" aria-label="Home Assistant menu"')}<span class="brand-icon" aria-hidden="true">${BRAND_ICON}</span><div><strong>HeatZone <span>Pilot</span></strong><small>Advanced Heating Management</small></div></div>
      <div class="header-right"><span class="version">${esc(s?.version ?? "")}</span><select name="language" aria-label="Language"><option value="de" ${this._lang === "de" ? "selected" : ""}>DE</option><option value="en" ${this._lang === "en" ? "selected" : ""}>EN</option></select></div></header>
      <nav aria-label="HeatZone Pilot">${["overview", "live", "history", "notifications", "help"].map((p) => this._button(`page:${p}`, this.t(p), `class="nav ${this._page === p ? "active" : ""}" aria-current="${this._page === p ? "page" : "false"}"`)).join("")}</nav>
      <main class="${this._page === "history" ? "history-main" : ""}">${
        s
          ? `<details class="mode" ${expanded ? "open" : ""}><summary><span class="mode-row"><span class="badge ${s.simulation ? "sim" : "monitor"}">${esc(this.t(s.mode === "control" ? "control" : s.simulation ? "simulation" : "monitor"))}</span><span class="subtle">${s.simulation ? `${this.t("elapsed")}: ${duration(s.now)}` : this.t("hardwareChecks")}</span></span></summary>
        <div class="notice">${esc(this.t(s.mode === "control" ? "controlNotice" : s.simulation ? "simNotice" : "monitorNotice"))}</div></details>`
          : ""
      }
      ${this._error ? `<div class="error" role="alert">${esc(this._error)} ${this._button("retry", this.t("retry"))}</div>` : ""}
      ${s ? this._content() : `<div class="empty"><div class="spinner"></div><h2>${esc(this.t("loading"))}</h2></div>`}</main>
      ${this._dialog ? this._dialogHtml() : ""}`;
    if (this._dialog)
      requestAnimationFrame(() =>
        this.shadowRoot
          .querySelector('.dialog input:not([type="checkbox"]), .dialog button')
          ?.focus({ preventScroll: true }),
      );
    if (
      this._page === "history" &&
      this._chartActive &&
      this._plot?.samples.length
    )
      this._showChartPoint(
        nearestSample(this._plot.samples, this._chartHoverTime),
      );
  }
  _content() {
    if (this._page === "notifications") return this._notifications();
    if (this._page === "help") return this._help();
    if (!this._state.zones.length)
      return `<section class="empty"><div class="empty-icon">⌂</div><h1>${esc(this.t("empty"))}</h1><p>${esc(this.t("emptyText"))}</p>${this._button("add", this.t("add"), 'class="primary"')}</section>`;
    if (this._page === "live") return this._live();
    if (this._page === "history") return this._history();
    return this._overview();
  }
  _overview() {
    const s = this._state,
      groups = new Map();
    for (const z of s.zones) {
      const g = z.config.group || this.t("zones");
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(z);
    }
    return `<div class="section-head"><div><h1>${esc(this.t(this._page))}</h1><p class="subtle">${s.zones.length} ${esc(this.t("zones"))}${s.heat_demand != null ? ` · <span class="demand"><span class="dot ${s.heat_demand ? "warm" : ""}"></span>${this._tr("Zentraler Wärmebedarf", "Central heat demand")} · ${this.t(s.heat_demand ? "on" : "off")}</span>` : ""}</p></div><div class="actions">${this._button("vacation", this._tr("Urlaub", "Vacation") + " · " + this.t(s.configuration?.vacation?.enabled ? "on" : "off"), !s.controls_allowed ? "disabled" : "")}${this._button("summer", `${this.t("summer")}: ${this.t(s.summer ? "on" : "off")}`, `${!s.controls_allowed ? "disabled" : ""} aria-pressed="${s.summer}"`)}${this._button("add", this.t("add"), 'class="primary"')}</div></div>
      ${[...groups].map(([group, zones]) => `<section><h2 class="group-title">${esc(group)}</h2><div class="zone-grid">${zones.map((z) => this._zoneCard(z)).join("")}</div></section>`).join("")}`;
  }
  async _loadOverview() {
    const s = this._state;
    if (
      !s?.history_available ||
      s.simulation ||
      !s.zones.length ||
      this._overviewLoading
    )
      return;
    const pairs = s.zones.map((z) => [
      z.config.id,
      Object.fromEntries(
        Object.entries(z.history_entities ?? {}).filter(([k]) =>
          ["temperature", "opened"].includes(k),
        ),
      ),
    ]);
    const signature = JSON.stringify(pairs);
    if (
      this._overviewSignature === signature &&
      Date.now() - this._overviewTime < 60000
    )
      return;
    const ids = pairs.flatMap(([, m]) =>
      Object.values(m).map((x) => x.entity_id),
    );
    if (!ids.length) return;
    const end = Date.now() / 1000,
      start = Math.min(end - 86400, new Date().setHours(0, 0, 0, 0) / 1000);
    this._overviewLoading = true;
    try {
      const result = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: new Date(start * 1000).toISOString(),
        end_time: new Date(end * 1000).toISOString(),
        entity_ids: ids,
        include_start_time_state: true,
        significant_changes_only: false,
        minimal_response: false,
        no_attributes: false,
      });
      this._daily = new Map(
        pairs.map(([id, m]) => [id, mergeHistory(result, m, start, end)]),
      );
    } catch {
      this._daily = new Map();
    } finally {
      this._overviewLoading = false;
      this._overviewTime = Date.now();
      this._overviewSignature = signature;
      if (
        this.isConnected &&
        this._page === "overview" &&
        !this._dialog &&
        !this.shadowRoot.querySelector("details.tools[open]")
      )
        this._render();
    }
  }
  _dailyView(z) {
    const end = Date.now() / 1000,
      start = end - 86400;
    const points = this._state.simulation
      ? (z.history ?? []).map((p) => ({
          ...p,
          time: p.time + end - this._state.now,
        }))
      : (this._daily?.get(z.config.id) ?? []);
    if (!points.length) return "";
    const today = new Date().setHours(0, 0, 0, 0) / 1000;
    const stats = periodStats(
      clipHistory(points, today, Math.min(end, points.at(-1).time)),
    );
    const d = miniPath(
      reduceHistory(clipHistory(points, start, end), 60),
      start,
      end,
    );
    return `<div class="daily">${d ? `<svg viewBox="0 0 240 36" role="img" aria-label="24 h"><path d="${d}" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>` : ""}<small>24 h · ${this._tr("Heute geheizt", "Heating today")} ${duration(stats.heat)} · ${stats.starts ?? "—"} ${this._tr("Starts", "starts")}</small></div>`;
  }
  _zoneCard(z) {
    const c = z.config,
      s = z.state,
      sim = this._state.controls_allowed;
    const age = z.inputs?.sample_age ?? z.inputs?.ages?.wall;
    const lo = z.inputs?.batteries?.filter((b) => b.low) ?? [];
    const unknown =
      !this._state.simulation &&
      (z.inputs?.actuator_online === false || z.execution?.status === "error");
    const v = this._state.configuration?.vacation;
    const mode = c.frost
      ? this._tr("Frostschutz", "Frost mode")
      : v?.enabled && (!v.group || v.group === c.group)
        ? this._tr("Urlaub", "Vacation")
        : "";
    const exercise = s.exercise_until != null;
    const inc = c.target_step ?? 0.5;
    return `<article class="card zone-card ${s.opened && !unknown && !exercise ? "heating" : ""}"><div class="card-top"><h3>${esc(c.name)}</h3><div class="zone-controls"><span class="polarity">${esc(c.polarity)}</span><button type="button" class="zone-power ${s.enabled ? "is-on" : ""}" data-action="enable:${esc(c.id)}" role="switch" aria-checked="${!!s.enabled}" aria-label="${esc(`${c.name}: ${this.t("zonePower")}`)}" aria-busy="${this._pendingZone === c.id}" ${!sim || this._busy || this._pendingZone === c.id ? "disabled" : ""}><span class="switch-track" aria-hidden="true"><span></span></span><span>${esc(this.t(this._pendingZone === c.id ? "switching" : s.enabled ? "on" : "off"))}</span></button></div></div>
      <div class="readings"><div class="temp">${temperature(s.temperature.value)}</div><strong>${humidity(z.inputs?.humidity)}</strong></div><div class="source">${esc(this.l(s.temperature.source))}${Number.isFinite(age) ? ` · ${this._tr("Primärwert", "Primary")} ${duration(age)}` : ""}</div>
 ${mode ? `<div class="inline-note">${mode} · ${temperature(z.effective_target)}</div>` : ""}
 ${lo.length ? `<div class="inline-note alarm">${this._tr("Batterie schwach", "Low battery")} · ${esc(lo.map((b) => b.name).join(", "))}</div>` : ""}
 ${c.contacts?.length ? `<div class="inline-note">${this._tr("Fenster", "Window")} · ${z.inputs?.contact_open == null ? this._tr("unbekannt", "unknown") : z.inputs.contact_open ? this._tr("offen", "open") : this._tr("geschlossen", "closed")}</div>` : ""}
      <div class="setpoint"><span>${esc(this.t("target"))}</span><div class="stepper">${this._button("down:" + c.id, "−", !sim || z.sync?.pending != null || s.target - inc < c.min_target ? "disabled" : "")}<strong>${temperature(s.target)}</strong>${this._button("up:" + c.id, "+", !sim || z.sync?.pending != null || s.target + inc > c.max_target ? "disabled" : "")}</div></div>
      ${z.sync?.pending != null ? `<div class="inline-note" role="status">${esc(this.t("pendingTarget"))}: ${temperature(z.sync.pending)}</div>` : ""}
      ${z.sync?.failed_target != null ? `<div class="inline-note" role="status">${esc(this.t("failedTarget"))}: ${temperature(z.sync.failed_target)}</div>` : ""}
      <div class="state"><span class="dot ${s.opened && !unknown && !exercise ? "warm" : ""}"></span>${esc(this.l(unknown ? "actuator_unavailable" : s.reason))}
 ${s.blocked_seconds > 0 ? `<b data-until="${(this._receivedAt ?? Date.now() / 1000) + s.blocked_seconds}">${duration(s.blocked_seconds)}</b>` : ""}
 ${s.opened && !unknown && !exercise && Number.isFinite(s.last_transition) ? ` · ${this._tr("seit", "for")} ${duration(Math.max(0, this._state.now - s.last_transition))}` : ""}</div>
 ${exercise ? `<div class="inline-note">${this._tr("Ventil schließt in", "Valve closes in")} ${duration(Math.max(0, s.exercise_until - this._state.now))}</div>` : ""}
 ${this._dailyView(z)}
      ${s.temperature.issue ? `<div class="inline-note ${s.temperature.severity === "alarm" ? "alarm" : ""}">${esc(this.l(s.temperature.issue))}</div>` : ""}
      ${c.ventilation?.enabled ? `<div class="inline-note">${esc(this.t("vent_status_" + (z.ventilation?.status ?? "learning")))}${z.ventilation?.active ? ` · ${duration(z.ventilation.elapsed)}` : ""}${z.ventilation?.heating_paused ? ` · ${esc(this.t("ventPaused"))}` : ""}</div>` : ""}
      <div class="card-actions">${this._button("trend:" + c.id, this.t("history"))}${this._button(`live:${c.id}`, this.t("live"))}
 ${this._button("diagnose:" + c.id, this._tr("Diagnose", "Diagnostics"))}</div>
 <details class="tools"><summary>⋮ ${this._tr("Verwalten", "Manage")}</summary><div class="card-actions">${this._button(`edit:${c.id}`, this.t("edit"))}${this._button("copy:" + c.id, this._tr("Kopieren", "Copy"))}${this._button("frost:" + c.id, this._tr("Frostschutz", "Frost mode"), sim ? "" : "disabled")}${this._button(`ventilation:${c.id}`, this.t("ventilation"))}</div>
      <div class="card-actions">${this._button(`delete:${c.id}`, this.t("remove"), 'class="danger"')}</div></details></article>`;
  }
  _zonePicker() {
    return this._select(
      "selectedZone",
      this.t("zone"),
      this.zone?.config.id,
      this._state.zones.map((z) => ({
        value: z.config.id,
        label: z.config.name,
      })),
    );
  }
  _simulationTools() {
    const s = this._state;
    if (!s.simulation) return "";
    return `<section class="card sim-tools"><div><h3>${esc(this.t("simulation"))}</h3><p class="subtle">${s.paused ? esc(this.t("paused")) : `${this.t("elapsed")}: ${duration(s.now)}`}</p></div>
      <div class="actions">${this._button("sim", this.t("input"))}${this._button("pause", this.t(s.paused ? "resume" : "pause"), `aria-pressed="${s.paused}"`)}${this._button("advance:60", this.t("plusMinute"))}${this._button("advance:3600", this.t("plusHour"))}${this._button("advance:86400", this.t("plusDay"))}${this.zone?.config.valve_protection ? this._button("advance:604800", this._tr("+ 7 Tage", "+ 7 days")) + this._button("advance:300", this._tr("+ 5 Min.", "+ 5 min")) : ""}</div></section>`;
  }
  _actorInfo(config) {
    return this._state.catalog?.actuators.find(
      (item) => item.entity_id === config.actuator,
    );
  }
  _wallLabel(config) {
    return this.t(
      (config.source_kind ?? "st1820") === "st1820" ? "wall" : "primaryReading",
    );
  }
  _sourceHasTarget(config) {
    return (
      (config.source_kind ?? "st1820") === "st1820" ||
      (config.source_kind === "climate" && config.sync_target)
    );
  }
  _primaryReview(config) {
    const sensor = config.source_kind === "sensor",
      entity = sensor ? config.temperature_sensor : config.thermostat;
    const list = sensor
      ? this._state.catalog.sensors
      : this._state.catalog.thermostats;
    return `<div><dt>${esc(this.t(sensor ? "temperatureSensor" : config.source_kind === "climate" ? "genericThermostat" : "thermostat"))}</dt><dd>${esc(list.find((x) => x.entity_id === entity)?.name || entity)}</dd></div>`;
  }
  _actorNote(config) {
    if (this._state.simulation) return "";
    const actor = this._actorInfo(config);
    if (!actor) return "";
    return `<p class="notice">${esc(this.t(actor.local_timeout ? "actorShellyHelp" : "actorGenericHelp"))}</p>`;
  }
  _live() {
    const z = this.zone,
      s = z.state,
      inp = z.inputs;
    const rows = [
      [
        "power",
        typeof inp.power === "number" ? `${inp.power.toFixed(1)} W` : "—",
      ],
      ["source", this.l(s.temperature.source)],
      ["wall", temperature(inp.wall_reported ?? inp.wall)],
      ["deviceOffset", temperature(inp.device_offset)],
      [
        "calibration",
        z.execution?.offset_issue
          ? this.l(z.execution.offset_issue)
          : z.calibration
            ? this.l(z.calibration)
            : "—",
      ],
      [
        "execution",
        z.execution
          ? z.execution.issue
            ? errorText(z.execution.issue, this._lang)
            : this.l(z.execution.status)
          : "—",
      ],
      ["mean", temperature(s.temperature.reference_mean)],
      ["filtered", temperature(s.filtered)],
      ["relay", s.relay == null ? "—" : this.t(s.relay ? "on" : "off")],
      [
        "localTimeout",
        this.t(
          this._state.simulation
            ? "timeoutSimulated"
            : inp.local_timeout === false
              ? "timeoutNone"
              : inp.local_timeout === true
                ? z.execution?.timer_confirmed ||
                  (inp.actor_timer_remaining ?? 0) > 0
                  ? "timeoutConfirmed"
                  : "timeoutPending"
                : "timeoutUnknown",
        ),
      ],
      ["remaining", duration(s.lease_remaining)],
      ["lock", duration(s.blocked_seconds)],
      ["sync", this.l(z.sync.status)],
      ["pendingTarget", temperature(z.sync.pending)],
      ["failedTarget", temperature(z.sync.failed_target)],
      ["hours", duration(s.heating_seconds)],
      ["cycles", s.cycles],
      [
        "ventilation",
        this.t("vent_status_" + (z.ventilation?.status ?? "disabled")),
      ],
      ["ventDuration", duration(z.ventilation?.elapsed)],
      [
        "ventAbsolute",
        z.ventilation?.absolute_humidity == null
          ? "—"
          : `${z.ventilation.absolute_humidity.toFixed(2)} g/m³`,
      ],
      ["ventSampleAge", duration(z.ventilation?.sample_age)],
      ["ventPauseRemaining", duration(z.ventilation?.pause_remaining)],
    ];
    return `<div class="section-head"><h1>${esc(this.t("live"))}</h1>${this._zonePicker()}</div>${this._simulationTools()}${this._actorNote(z.config)}
      <div class="live-grid"><section class="card"><div class="card-top"><h2>${esc(z.config.name)}</h2><span class="badge">${esc(z.config.polarity)}</span></div>
      <div class="metric-grid"><div><small>${esc(this.t("actual"))}</small><div class="temp">${temperature(s.temperature.value)}</div></div><div><small>${esc(this.t("target"))}</small><div class="temp secondary">${temperature(s.target)}</div></div></div>
      <div class="decision">${esc(this.l(s.reason))}</div><dl>${rows
        .filter(
          ([key]) =>
            (z.config.source_kind ?? "st1820") === "st1820" ||
            !["deviceOffset", "calibration"].includes(key),
        )
        .map(
          ([key, value]) =>
            `<div><dt>${esc(key === "wall" ? this._wallLabel(z.config) : this.t(key))}</dt><dd>${esc(value)}</dd></div>`,
        )
        .join("")}</dl></section>
      <section class="card"><h2>${esc(this.t("events"))}</h2>${this._events(z.config.id)}</section></div>`;
  }
  _ruleLabel(name) {
    if (this._lang !== "en") return name;
    const names = {
      Störung: "Fault",
      Erinnerung: "Reminder",
      "Heizfreigabe läuft bald ab": "Heating lease expires soon",
      "Heizfreigabe abgelaufen": "Heating lease expired",
      Lüftungshinweis: "Airing",
      "Fenster prüfen": "Check windows",
      "Lüftungssignal abgeklungen": "Airing ended",
    };
    return Object.hasOwn(names, name) ? names[name] : name;
  }
  _events(zoneId = null) {
    const events = this._state.events
      .filter((e) => !zoneId || e.zone_id === zoneId || !e.zone_id)
      .slice(0, 35);
    return events.length
      ? `<ol class="event-list">${events.map((e) => `<li><time>${esc(new Date(e.at).toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", second: "2-digit" }))}${e.simulation_seconds != null ? `<small>+${duration(e.simulation_seconds)}</small>` : ""}</time><span class="${e.severity === "alarm" ? "alarm" : ""}">${e.notification ? `${esc(e.notification.rule === "recovery" ? this.l("recovery") : this._ruleLabel(e.notification.rule))}: ${esc(this.l(e.notification.issue))}` : esc(this.l(e.message))}</span></li>`).join("")}</ol>`
      : `<p class="subtle">${esc(this.t("noEvents"))}</p>`;
  }
  _series() {
    const z = this.zone,
      tr = this._tr.bind(this);
    return [
      ["temperature", this.t("actual"), "control-line"],
      ["target", this.t("target"), "target-line"],
      ["wall", this._wallLabel(z.config), "wall-line"],
      ["humidity", this.t("humidityHistory"), "humidity-line"],
      ["filtered", tr("Gefiltert", "Filtered"), "filtered-line"],
      ...(this._comparison()
        ? [["compare", this._comparison().config.name, "compare-line"]]
        : []),
      ["fault", tr("Störung", "Fault"), "fault-line"],
      ["blocked", tr("Mindestzeit", "Dwell lock"), "blocked-line"],
      ...(z.config.ventilation?.enabled
        ? [["airing", tr("Lüftung", "Airing"), "airing-line"]]
        : []),
    ];
  }
  _comparison() {
    return this._state.zones.find(
      (z) => z !== this.zone && z.config.id === this._compare,
    );
  }
  _periodSummary(data) {
    if (!data?.samples?.length) return "";
    const p = periodStats(data.samples),
      tr = this._tr.bind(this);
    const rows = [
      ["Min · Ø · Max", [p.min, p.avg, p.max].map(temperature).join(" · ")],
      [
        tr("Komfort ±0,5 °C", "Comfort ±0.5 °C"),
        p.comfort == null ? "—" : p.comfort + " %",
      ],
      [
        tr("Geheizt · Starts", "Heating · starts"),
        duration(p.heat) + " · " + (p.starts ?? "—"),
      ],
    ];
    if (this.zone.config.ventilation?.enabled)
      rows.push([
        tr("Lüftung · Starts", "Airing · starts"),
        duration(p.air) + " · " + (p.airStarts ?? "—"),
      ]);
    return `<div class="stats">${rows.map(([k, v]) => `<div><small>${esc(k)}</small><strong>${esc(v)}</strong></div>`).join("")}</div><small>${tr("Erfasste Zeit für Temperatur / Ventil", "Temperature / valve coverage")} · ${duration(p.coverage)} / ${duration(p.known)} ${tr("von", "of")} ${duration(data.end - data.start)}</small>`;
  }
  _history() {
    const z = this.zone;
    const key = this._historyKey();
    let data = this._historyData?.key === key ? this._historyData : null;
    if (this._state.simulation) {
      const now = Date.now() / 1000;
      const bounds = historyRange(
        this._historyPeriod,
        this._historyOffset,
        now,
        this._historyCustom,
      );
      const anchor = now - this._state.now;
      data = bounds
        ? {
            ...bounds,
            samples: clipHistory(
              z.history.map((s) => ({ ...s, time: anchor + s.time })),
              bounds.start,
              bounds.end,
            ),
          }
        : null;
    }
    const other = this._comparison();
    if (this._state.simulation && data && other) {
      const shift = Date.now() / 1000 - this._state.now;
      data.samples = withComparison(
        data.samples,
        clipHistory(
          other.history.map((p) => ({ ...p, time: p.time + shift })),
          data.start,
          data.end,
        ),
      );
    }
    this._historyBase = data;
    if (
      data &&
      Number.isFinite(data.start) &&
      Number.isFinite(data.end) &&
      this._historyZoom?.key === key
    ) {
      const view = panHistory(this._historyZoom, data, 0);
      if (view)
        data = {
          ...data,
          ...view,
          samples: clipHistory(data.samples, view.start, view.end),
        };
    }
    if (data && !z.config.ventilation?.enabled)
      data = {
        ...data,
        samples: data.samples.map((p) => ({ ...p, airing: null })),
      };
    this._rawPlot = data;
    const hidden = this._hidden ?? new Set();
    this._plot =
      data && hidden.size
        ? {
            ...data,
            samples: data.samples.map((s) => ({
              ...s,
              ...Object.fromEntries([...hidden].map((k) => [k, null])),
            })),
          }
        : data;
    const svg = data
      ? chart(reduceHistory(this._plot.samples), this._lang, data, {
          smooth: this._smoothCurves !== false,
        })
      : "";
    const period = this._historyPeriod ?? "24h";
    const controls = `<div class="history-controls">${this._select(
      "historyPeriod",
      this.t("period"),
      period,
      HISTORY_PERIODS.map((value) => ({
        value,
        label: this.t(`period_${value}`),
      })),
    )}<div class="actions">${this._button("history:previous", this.t("previousPeriod"), period === "custom" ? "disabled" : "")}${this._button("history:next", this.t("nextPeriod"), period === "custom" || !this._historyOffset ? "disabled" : "")}${this._button("history:refresh", this.t("refreshHistory"))}</div></div>`;
    const custom =
      period === "custom"
        ? `<div class="history-controls">${this._field("historyStart", this.t("historyFrom"), this._historyCustom.start ?? "", { type: "datetime-local" })}${this._field("historyEnd", this.t("historyTo"), this._historyCustom.end ?? "", { type: "datetime-local" })}</div>`
        : "";
    const message =
      this._historyLoading === key
        ? this.t("loading")
        : data?.error === "range"
          ? this.t("historyRangeInvalid")
          : data?.error
            ? this.t("historyUnavailable")
            : this.t("noHistory");
    const zoomed =
      !!data &&
      (data.start > this._historyBase.start + 0.001 ||
        data.end < this._historyBase.end - 0.001);
    const zoomFactor =
      data && data.end > data.start
        ? (this._historyBase.end - this._historyBase.start) /
          (data.end - data.start)
        : 1;
    const zoomControls = `<div class="chart-toolbar"><div class="chart-zoom" role="group" aria-label="${esc(this.t("zoomControls"))}">${[
      [
        "pan-left",
        "←",
        "zoomLeft",
        !svg || !zoomed || data.start <= this._historyBase.start + 0.001,
      ],
      ["zoom-out", "−", "zoomOut", !svg || !zoomed],
      ["zoom-in", "+", "zoomIn", !svg || data.end - data.start <= 60],
      [
        "pan-right",
        "→",
        "zoomRight",
        !svg || !zoomed || data.end >= this._historyBase.end - 0.001,
      ],
    ]
      .map(([action, text, label, disabled]) =>
        this._button(
          "history:" + action,
          text,
          `class="chart-icon" aria-label="${esc(this.t(label))}" title="${esc(this.t(label))}" ${disabled ? "disabled" : ""}`,
        ),
      )
      .join(
        "",
      )}<span class="zoom-factor">${Number(zoomFactor.toFixed(1))}×</span>${this._button("history:zoom-reset", this.t("zoomReset"), !zoomed ? "disabled" : "")}</div>${this._check("smoothCurves", this.t("smoothCurves"), this._smoothCurves !== false)}</div>`;
    return `<div class="section-head"><h1>${esc(this.t("history"))}</h1>${this._zonePicker()}</div>${this._simulationTools()}
      <section class="card"><h2>${esc(z.config.name)}</h2>${controls}${custom}<div class="actions">${this._state.zones.length > 1 ? this._select("comparison", this._tr("Vergleich", "Compare"), this._compare ?? "", [{ value: "", label: "—" }, ...this._state.zones.filter((x) => x !== z).map((x) => ({ value: x.config.id, label: x.config.name }))]) : ""}${this._button("csv", "CSV", data?.samples.length ? "" : "disabled")}</div>${zoomControls}<p class="subtle">${Number.isFinite(data?.start) ? esc(`${new Date(data.start * 1000).toLocaleString(this._lang)} – ${new Date(data.end * 1000).toLocaleString(this._lang)}`) : ""}</p>
      ${svg ? `<div class="history-chart" tabindex="0" role="group" aria-label="${esc(this.t("chartHelp"))}">${svg}<div class="chart-crosshair" hidden></div><div class="chart-tooltip" role="status" hidden></div></div><p class="subtle">${esc(this.t("chartHelp"))}<small class="zoom-hint">${this._tr("Zoomen mit Mausrad, Shift + Mausrad oder zwei Fingern.", "Zoom with the wheel, Shift + wheel or two fingers.")}</small></p>` : `<p role="status">${esc(message)}</p>`}
      <div class="legend">${this._series()
        .map(
          ([k, title, css]) =>
            `<button data-action="curve:${k}" aria-pressed="${!hidden.has(k)}"><span class="${css}">${esc(title)}</span></button>`,
        )
        .join(
          "",
        )}<span class="heating-on">${esc(this.t("heatingOn"))}</span><span class="heating-off">${esc(this.t("heatingOff"))}</span><span class="heating-unknown">${esc(this.t("heatingUnknown"))}</span></div>${this._periodSummary(data)}<p class="subtle">${esc(this.t("curveHelp"))}</p><p class="subtle">${esc(this.t("heatingHistoryHelp"))}</p><p class="subtle">${esc(this.t("recorder"))}</p></section>`;
  }
  _historyKey() {
    return JSON.stringify([
      this.zone?.config.id,
      this._compare ?? "",
      this.zone?.config.ventilation?.enabled,
      this._historyPeriod ?? "24h",
      this._historyOffset ?? 0,
      this._historyCustom ?? {},
    ]);
  }
  async _loadHistory(force = false) {
    if (
      !this._hass ||
      !this.zone ||
      this._state.simulation ||
      this._page !== "history"
    )
      return;
    const key = this._historyKey();
    if (
      !force &&
      (this._historyLoading === key ||
        (this._historyData?.key === key &&
          Date.now() - this._historyData.loadedAt < 60000))
    )
      return;
    const bounds = historyRange(
      this._historyPeriod,
      this._historyOffset,
      Date.now() / 1000,
      this._historyCustom,
    );
    const entities = { ...this.zone.history_entities };
    const other = this._comparison()?.history_entities?.temperature;
    if (other) entities.compare = other;
    const sequence = ++this._historySequence;
    this._historyLoading = key;
    this._render();
    try {
      if (!bounds) throw Error("range");
      if (!this._state.history_available || !Object.keys(entities).length)
        throw Error("history");
      const result = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: new Date(bounds.start * 1000).toISOString(),
        end_time: new Date(bounds.end * 1000).toISOString(),
        entity_ids: Object.values(entities).map((e) => e.entity_id),
        include_start_time_state: true,
        significant_changes_only: false,
        minimal_response: false,
        no_attributes: false,
      });
      if (sequence !== this._historySequence) return;
      this._historyData = {
        ...bounds,
        key,
        samples: mergeHistory(result, entities, bounds.start, bounds.end),
        loadedAt: Date.now(),
      };
    } catch (error) {
      if (sequence !== this._historySequence) return;
      this._historyData = {
        ...(bounds ?? {}),
        key,
        samples: [],
        error: error.message === "range" ? "range" : "history",
        loadedAt: Date.now(),
      };
    } finally {
      if (sequence === this._historySequence) {
        this._historyLoading = "";
        if (this.isConnected) this._render();
      }
    }
  }
  _chartPointer(event) {
    const wrapper = event.target.closest?.(".history-chart");
    if (!wrapper || !this._plot?.samples.length) return;
    const rect = wrapper.querySelector("svg").getBoundingClientRect();
    this._chartPointerY = event.clientY - wrapper.getBoundingClientRect().top;
    const ratio = Math.max(
      0,
      Math.min(
        1,
        (((event.clientX - rect.left) / rect.width) * CHART_LAYOUT.width -
          CHART_LAYOUT.left) /
          (CHART_LAYOUT.right - CHART_LAYOUT.left),
      ),
    );
    this._showChartPoint(
      nearestSample(
        this._plot.samples,
        this._plot.start + ratio * (this._plot.end - this._plot.start),
      ),
    );
  }
  _showChartPoint(index) {
    const wrapper = this.shadowRoot.querySelector(".history-chart");
    const sample = this._plot?.samples[index];
    if (!wrapper || !sample) return;
    this._chartIndex = index;
    this._chartActive = true;
    this._chartHoverTime = sample.time;
    const x =
      CHART_LAYOUT.left +
      ((CHART_LAYOUT.right - CHART_LAYOUT.left) *
        (sample.time - this._plot.start)) /
        (this._plot.end - this._plot.start);
    const crosshair = wrapper.querySelector(".chart-crosshair"),
      tooltip = wrapper.querySelector(".chart-tooltip"),
      svg = wrapper.querySelector("svg");
    crosshair.hidden = tooltip.hidden = false;
    crosshair.style.left = `${(x / CHART_LAYOUT.width) * 100}%`;
    crosshair.style.top = `${(CHART_LAYOUT.top / CHART_LAYOUT.height) * 100}%`;
    crosshair.style.bottom = `${(1 - CHART_LAYOUT.heatingBottom / CHART_LAYOUT.height) * 100}%`;
    tooltip.style.left = `${Math.max(0, Math.min(wrapper.clientWidth - Math.min(230, wrapper.clientWidth), (x / CHART_LAYOUT.width) * wrapper.clientWidth + (x > CHART_LAYOUT.width / 2 ? -240 : 12)))}px`;
    tooltip.innerHTML = `<strong>${esc(new Date(sample.time * 1000).toLocaleString(this._lang))}</strong>${[
      ["temperature", "actual", "control-line"],
      ["target", "target", "target-line"],
      ["wall", "wall", "wall-line"],
      ["humidity", "humidityHistory", "humidity-line"],
      ["filtered", this._tr("Gefiltert", "Filtered"), "filtered-line"],
      ...(this._comparison()
        ? [["compare", this._comparison().config.name, "compare-line"]]
        : []),
    ]
      .filter(([key]) => !this._hidden?.has(key))
      .map(
        ([key, title, css]) =>
          `<div><span class="${css}">${esc(key === "wall" ? this._wallLabel(this.zone.config) : ["compare", "filtered"].includes(key) ? title : this.t(title))}</span><b>${key === "humidity" ? humidity(sample[key]) : temperature(sample[key])}</b></div>`,
      )
      .join(
        "",
      )}<div><span class="heating-${sample.opened === true ? "on" : sample.opened === false ? "off" : "unknown"}">${esc(this.t("heatingHistory"))}</span><b>${esc(this.t(sample.opened === true ? "heatingOn" : sample.opened === false ? "heatingOff" : "heatingUnknown"))}</b></div>`;
    tooltip.style.top = `${Math.max(8, Math.min(wrapper.clientHeight - (tooltip.offsetHeight || 180) - 8, (this._chartPointerY ?? 0) + 10))}px`;
    const low = Number(svg.dataset.low),
      high = Number(svg.dataset.high);
    for (const key of HISTORY_SERIES) {
      const point = wrapper.querySelector(`[data-point="${key}"]`);
      if (!point) continue;
      point.style.display =
        typeof sample[key] === "number" &&
        Number.isFinite(sample[key]) &&
        (key !== "humidity" || validHumidity(sample[key]))
          ? ""
          : "none";
      point.setAttribute("cx", x);
      point.setAttribute(
        "cy",
        CHART_LAYOUT.bottom -
          (CHART_LAYOUT.bottom - CHART_LAYOUT.top) *
            (key === "humidity"
              ? (sample[key] ?? 0) / 100
              : ((sample[key] ?? low) - low) / Math.max(1, high - low)),
      );
    }
  }
  _hideChartPoint() {
    this._chartActive = false;
    const wrapper = this.shadowRoot.querySelector(".history-chart");
    if (!wrapper) return;
    wrapper.querySelector(".chart-crosshair").hidden = true;
    wrapper.querySelector(".chart-tooltip").hidden = true;
    for (const point of wrapper.querySelectorAll("[data-point]"))
      point.style.display = "none";
  }
  _notifications() {
    const n = this._state.notifications;
    return `<div class="section-head"><h1>${esc(this.t("notifications"))}</h1>${this._button("notifications:edit", this.t("edit"), 'class="primary"')}</div>
      <p>${esc(this.t("notificationText"))}</p><section class="card"><div class="card-top"><h2>${esc(this.t("status"))}</h2><span class="badge">${this.t(n.enabled ? "on" : "off")}</span></div>
      <dl><div><dt>${esc(this.t("recovery"))}</dt><dd>${this.t(n.recovery ? "on" : "off")}</dd></div><div><dt>${esc(this.t("destinations"))}</dt><dd>${n.targets.length ? esc(n.targets.join(", ")) : "Home Assistant"}</dd></div></dl>
      <div class="table-wrap"><table><thead><tr><th>${esc(this.t("rule"))}</th><th>${esc(this.t("after"))}</th><th>${esc(this.t("clock"))}</th><th>${esc(this.t("issues"))}</th></tr></thead><tbody>${n.rules.map((r) => `<tr><td>${esc(this._ruleLabel(r.name))} ${!r.enabled ? `(${this.t("off")})` : ""}</td><td>${r.clock === "lease" && ((r.id === "critical" && r.after === 82800) || (r.id === "expiry" && r.after === 86400)) ? this._tr("Nach Zonentimer", "Per zone timer") : r.after / 60}</td><td>${esc(this.t(r.clock === "lease" ? "leaseClock" : "faultClock"))}</td><td>${r.issues.map((i) => esc(this.l(i))).join(", ")}</td></tr>`).join("")}</tbody></table></div>
      ${this._button("test_notification", this.t("test"))}<p class="subtle">${this._state.simulation ? esc(this.t("testHint")) : this._tr("Sendet an Home Assistant und alle gespeicherten Ziele.", "Sends to Home Assistant and all saved destinations.")}</p><p role="status">${esc(this._testResult ?? "")}</p></section><section class="card"><h2>${esc(this.t("events"))}</h2>${this._events()}</section>`;
  }
  _help() {
    return `<h1>${esc(this.t("help"))}</h1><div class="live-grid"><section class="card"><h2>HeatZone Pilot ${esc(this._state.version)}</h2><p>${esc(this.t("docsText"))}</p><p>${esc(this.t("safetyText"))}</p><p>${esc(this.t("syncText"))}</p></section>
      <section class="card"><h2>${esc(this.t("hardwareChecks"))}</h2><p>${esc(this.t("hardwareCheckScope"))}</p><dl>${Object.entries(
        this._state.hardware_checks,
      )
        .map(
          ([key, status]) =>
            `<div><dt>${esc(this.l(key))}</dt><dd>${esc(this.l(status))}</dd></div>`,
        )
        .join("")}</dl></section></div>
      <section class="card"><h2>${esc(this.t("export"))}</h2><p>${esc(this.t("exportNote"))}</p>${this._button("export", this.t("export"))}<p>${this._tr("Import nur bei leerer Zonenliste. Importierte Zonen sind ausgeschaltet.", "Import requires an empty zone list. Imported zones start disabled.")}</p><label>JSON · Import<input type="file" name="importFile" accept=".json,application/json" ${this._state.zones.length ? "disabled" : ""}></label></section>`;
  }
  async _preview(file) {
    if (!file) return;
    try {
      if (file.size > 1048576 || this._state.zones.length) throw Error();
      const data = JSON.parse(await file.text());
      if (
        data?.schema !== 1 ||
        !Array.isArray(data.zones) ||
        !data.zones.length ||
        !data.zones.every((z) => typeof z?.name === "string")
      )
        throw Error();
      this._dialog = { kind: "import", data, revision: this._state.revision };
      this._clearError();
    } catch {
      this._showError(
        this._tr(
          "Ungültige Konfiguration oder größer als 1 MB.",
          "Invalid configuration or larger than 1 MB.",
        ),
      );
    }
    this._render();
  }
  _diagnosis(z) {
    const s = z.state,
      c = z.config,
      t = z.effective_target ?? s.target,
      inp = z.inputs ?? {},
      tr = this._tr.bind(this);
    const checks = [];
    if (inp.actuator_online === false || z.execution?.status === "error")
      checks.push(
        tr(
          "Relaiszustand unbestätigt. Prüfe den Aktor in Home Assistant.",
          "Relay unconfirmed. Check the actuator in Home Assistant.",
        ),
      );
    if (s.temperature.value == null)
      checks.push(
        tr(
          "Keine gültige Temperatur. Prüfe den letzten Sensorbericht und das erlaubte Alter.",
          "No valid temperature. Check the last sensor report and age limit.",
        ),
      );
    if (c.contacts?.length && inp.contact_open == null)
      checks.push(
        tr(
          "Kontaktstatus unbekannt. Prüfe die Fensterkontakte.",
          "Unknown window state. Check the contacts.",
        ),
      );
    if (s.exercise_until != null)
      checks.push(
        tr(
          "Das Ventil bewegt sich zum Schutz vor Festsitzen. Die Zone fordert dabei keine Wärme an.",
          "Valve exercise is running. This zone is not requesting heat.",
        ),
      );
    if (s.blocked_seconds > 0)
      checks.push(
        tr("Mindestzeit läuft noch für ", "Minimum time remaining ") +
          duration(s.blocked_seconds),
      );
    if (s.reason === "summer" || s.reason === "disabled")
      checks.push(
        tr(
          "Die Regelung ist gesperrt. Prüfe Sommerbetrieb und Zonenschalter.",
          "Heating is inhibited. Check summer mode and the zone switch.",
        ),
      );
    if (s.reason === "window_open")
      checks.push(
        tr(
          "Mindestens ein Fenster ist offen. Die Heizpause ist aktiv.",
          "A window is open. Heating is paused.",
        ),
      );
    if (z.sync?.failed_target != null)
      checks.push(
        tr(
          "Sollwert nicht bestätigt. Prüfe das Thermostat.",
          "Setpoint not confirmed. Check the thermostat.",
        ),
      );
    const low = t - c.cold_tolerance,
      high = t + c.hot_tolerance;
    if (!checks.length && Number.isFinite(s.filtered))
      checks.push(
        s.filtered <= low
          ? tr(
              "Die Einschaltschwelle ist erreicht.",
              "The heating threshold is reached.",
            )
          : s.filtered >= high
            ? tr(
                "Die Abschaltschwelle ist erreicht.",
                "The stop threshold is reached.",
              )
            : tr(
                "Der Wert liegt zwischen den Schwellen. Die Zone behält ihren Zustand.",
                "Inside the hysteresis band. The zone keeps its current state.",
              ),
      );
    if (c.valve_protection && Number.isFinite(z.exercise_in))
      checks.push(
        z.exercise_in === 0
          ? tr(
              "Ventilschutz fällig. Warte auf Freigabe.",
              "Valve exercise due. Waiting for eligibility.",
            )
          : tr(
              "Ventilschutz frühestens in ",
              "Next valve exercise in at least ",
            ) +
              Math.ceil(z.exercise_in / 3600) +
              " h",
      );
    return `<h3>${esc(c.name)} · ${esc(this.l(s.reason))}</h3>${checks.map((v) => `<p class="notice">${esc(v)}</p>`).join("")}<dl>${[[tr("Wirksamer Sollwert", "Effective target"), temperature(t)], [tr("Gefilterter Wert", "Filtered value"), temperature(s.filtered)], [tr("Ein bei ≤", "Start at ≤"), temperature(low)], [tr("Aus bei ≥", "Stop at ≥"), temperature(high)], ...(inp.batteries ?? []).map((b) => [b.name, b.level != null ? humidity(b.level) : b.low ? tr("schwach", "low") : "OK"])].map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`;
  }
  _dialogHtml() {
    const d = this._dialog;
    let content = "",
      actions = "",
      title = "";
    if (d.kind === "wizard") return this._wizardHtml();
    if (d.kind === "diagnose")
      return this._modal(
        this._tr("Diagnose", "Diagnostics"),
        this._diagnosis(d.zone),
        this._button("cancel", this.t("close")),
      );
    if (d.kind === "import") {
      title = this._tr("Import prüfen", "Review import");
      content = `<p>${this._tr("Zonen starten ausgeschaltet. Bei aktiver Regelung können die zugeordneten Ventile schließen. Prüfe zuerst die Zuordnung.", "Zones start disabled. Active control may close assigned valves. Check the assignments first.")}</p><ul>${d.data.zones.map((z) => `<li>${esc(z.name)} · ${esc(z.actuator)} · ${esc(z.thermostat || z.temperature_sensor)} · ${esc(z.polarity)}</li>`).join("")}</ul><p>${this.t("destinations")} · ${esc(d.data.notifications?.targets?.join?.(", ") || "Home Assistant")}</p>`;
      actions = this._button("import:confirm", "Import", 'class="primary"');
    } else if (d.kind === "frost" || d.kind === "vacation") {
      const frost = d.kind === "frost",
        v = this._state.configuration?.vacation ?? {
          enabled: false,
          target: 16,
          group: "",
        };
      title = frost
        ? this._tr("Frostschutz", "Frost mode") + " · " + d.zone.config.name
        : this._tr("Urlaub", "Vacation");
      const groups = [
        ...new Set(
          [v.group, ...this._state.zones.map((z) => z.config.group)].filter(
            Boolean,
          ),
        ),
      ];
      content =
        this._check(
          "enabled",
          this.t("on"),
          frost ? d.zone.config.frost : v.enabled,
        ) +
        this._field(
          "target",
          this.t("target") + " °C",
          frost ? (d.zone.config.frost_target ?? 8) : v.target,
          { min: 5, max: frost ? 15 : 30, step: 0.5 },
        ) +
        (frost
          ? ""
          : this._select("group", this.t("group"), v.group, [
              { value: "", label: this._tr("Alle Zonen", "All zones") },
              ...groups.map((g) => ({ value: g, label: g })),
            ])) +
        `<p>${this._tr("Nur für eingeschaltete Zonen. Sommerbetrieb und Heizpausen haben Vorrang. Frostschutz ersetzt den Sollwert, Urlaub begrenzt ihn nach oben. Der Wandregler bleibt unverändert.", "Enabled zones only. Summer mode and pauses take priority. Frost mode replaces the target, vacation caps it. The wall target stays unchanged.")}</p>`;
      actions = this._button("mode:save", this.t("save"), 'class="primary"');
    } else if (d.kind === "sim") {
      const z = this.zone,
        inp = z.inputs;
      title = this.t("input");
      content = `<div class="form-grid">${this._field("wall", this._wallLabel(z.config), inp.wall ?? 21, { min: -40, max: 85 })}${this._sourceHasTarget(z.config) ? this._field("target", this.t("wallTarget"), inp.target ?? 21, { min: z.config.min_target, max: z.config.max_target, step: z.config.target_step }) : ""}${this._field("humidity", this.t("humidity"), inp.humidity ?? 45, { min: 0, max: 100 })}</div>${this._check("wall_online", this.t("online"), inp.wall_online)}${this._check("actuator_online", this.t("actorOnline"), inp.actuator_online)}
        ${this._simulatedContact(z.config) ? this._check("contact_open", this._tr("Fenster offen", "Window open"), inp.contact_open) : ""}${z.config.references.map((ref, i) => `<div class="reference-input">${this._field(`ref_${i}`, `${this.t("reference")} ${i + 1}`, inp.references[ref] ?? 21, { min: -40, max: 85 })}${this._check(`fail_${i}`, this.t("unavailable"), inp.references[ref] == null)}</div>`).join("")}`;
      actions = this._button("sim:save", this.t("save"), 'class="primary"');
    } else if (d.kind === "delete") {
      title = this.t("remove");
      content = `<p>${esc(this.t("removeConfirm"))}</p>${!this._state.controls_allowed ? `<p>${esc(this.t("monitorDelete"))}</p>` : ""}`;
      actions = this._button(
        "delete:confirm",
        this.t("remove"),
        'class="danger"',
      );
    } else if (d.kind === "notifications") return this._notificationDialog();
    else if (d.kind === "ventilation")
      return this._modal(
        this.t("ventilation"),
        `<form id="ventilationForm">${this._ventilationFields(d.config)}</form>`,
        `${this._button("cancel", this.t("cancel"))}${this._button("ventilation:save", this.t("save"), 'class="primary"')}`,
      );
    return this._modal(
      title,
      `<form id="dialogForm">${content}</form>`,
      `${this._button("cancel", this.t("cancel"))}${actions}`,
    );
  }
  _modal(title, content, actions) {
    return `<div class="overlay"><section class="dialog" role="dialog" aria-modal="true" aria-labelledby="dialogTitle"><div class="dialog-title"><h2 id="dialogTitle">${esc(title)}</h2>${this._button("cancel", "×", `aria-label="${esc(this.t("close"))}" class="icon-button"`)}</div>${this._error ? `<div class="error" role="alert">${esc(this._error)}</div>` : ""}<div class="dialog-body">${content}</div><footer>${actions}</footer></section></div>`;
  }
  _simulatedContact(c) {
    return (
      c.contacts?.length &&
      (!Array.isArray(this._state.catalog?.contacts) ||
        c.contacts.includes("binary_sensor.virtual"))
    );
  }
  _contactFields(c) {
    const tr = this._tr.bind(this),
      catalog = this._state.catalog,
      sim = this._state.simulation;
    const offline = sim && !Array.isArray(catalog?.contacts);
    const contacts = new Map(
      (catalog?.contacts ?? []).map((x) => [
        x.entity_id,
        x.name +
          (x.available === false
            ? tr(" (nicht verfügbar)", " (unavailable)")
            : ""),
      ]),
    );
    if (sim)
      contacts.set(
        "binary_sensor.virtual",
        tr("Virtuelles Fenster", "Virtual window"),
      );
    for (const id of c.contacts ?? [])
      if (!contacts.has(id)) contacts.set(id, tr("Gespeichert", "Saved"));
    return `<fieldset class="window-settings"><legend>${tr("Fensterkontakte · optional", "Window contacts · optional")}</legend>
 ${offline ? `<p class="subtle">${tr("Offline-Demo. Du kannst eine echte Entitäts-ID vormerken. Der Fensterzustand wird hier simuliert. In Home Assistant kannst du den Kontakt direkt auswählen.", "Offline demo. Enter an entity ID to save it with the configuration. Window states are simulated here. In Home Assistant you can select the live contact.")}</p><label class="field"><span>${tr("Fensterkontakt per Entitäts-ID", "Window contact by entity ID")}</span><input type="text" name="contact_id" placeholder="binary_sensor.fenster_schlafzimmer" pattern="binary_sensor[.][a-z0-9_]+" maxlength="255"></label>` : sim ? `<p class="subtle">${tr("Echte Kontakte liefern ihren aktuellen Zustand. Heizung und Aktor bleiben simuliert.", "Real contacts supply their live state. Heating and actuators remain simulated.")}</p>` : ""}
 ${!contacts.size ? `<p class="subtle">${tr("Keine Fenster- oder Türkontakte in Home Assistant gefunden.", "No window or door contacts found in Home Assistant.")}</p>` : ""}
 <div class="contact-list">${[...contacts].map(([id, name]) => `<label class="check"><input type="checkbox" name="contacts" value="${esc(id)}" ${c.contacts?.includes(id) ? "checked" : ""}><span>${esc(name)}<small>${esc(id)}</small></span></label>`).join("")}</div>
 ${this._check("contact_pause", tr("Bei offenem Fenster Heizung pausieren", "Pause heating while a window is open"), c.contact_pause)}
 ${this._field("contact_delay", tr("Erinnerung nach (min)", "Remind after (min)"), (c.contact_delay ?? 600) / 60, { min: 0, max: 1440 })}</fieldset>`;
  }
  _wizardHtml() {
    const d = this._dialog,
      c = d.config,
      sim = this._state.simulation;
    let body = "";
    if (d.step === 0)
      body = `${this._field("name", this.t("name"), c.name, { type: "text" })}${this._field("group", this.t("group"), c.group, { type: "text", required: false })}`;
    if (d.step === 1) {
      const catalog = this._state.catalog;
      body = this._select(
        "source_kind",
        this.t("sourceKind"),
        c.source_kind ?? "st1820",
        ["st1820", "climate", "sensor"].map((value) => ({
          value,
          label: this.t("source_" + value),
        })),
      );
      if (sim)
        body += `<p class="notice">${esc(this.t("virtualHardware"))}</p>`;
      else {
        const sensor = c.source_kind === "sensor",
          list = sensor
            ? catalog.sensors
            : catalog.thermostats.filter(
                (x) => c.source_kind !== "st1820" || x.st1820 !== false,
              );
        body += this._select(
          sensor ? "temperature_sensor" : "thermostat",
          this.t(
            sensor
              ? "temperatureSensor"
              : c.source_kind === "climate"
                ? "genericThermostat"
                : "thermostat",
          ),
          sensor ? c.temperature_sensor : c.thermostat,
          [
            { value: "", label: this.t("select") },
            ...list.map((x) => ({
              value: x.entity_id,
              label: `${x.name} · ${x.entity_id}`,
            })),
          ],
        );
        body += this._select(
          "humidity_sensor",
          this.t("humiditySensor"),
          c.humidity_sensor ?? "",
          [
            { value: "", label: this.t("optionalHumidity") },
            ...(catalog.humidity_sensors ?? []).map((x) => ({
              value: x.entity_id,
              label: `${x.name} · ${x.entity_id}`,
            })),
          ],
        );
        body += this._select("actuator", this.t("actuator"), c.actuator, [
          { value: "", label: this.t("select") },
          ...catalog.actuators.map((x) => ({
            value: x.entity_id,
            label: `${x.name} · ${x.entity_id}`,
          })),
        ]);
      }
      if (c.source_kind === "climate")
        body += this._check(
          "sync_target",
          this.t("genericSync"),
          c.sync_target,
        );
      if (c.source_kind === "sensor")
        body += `<p class="notice">${esc(this.t("sensorHelp"))}</p>`;
      body += this._contactFields(c);
      body += this._select("polarity", this.t("polarity"), c.polarity, [
        { value: "NC", label: "NC · stromlos geschlossen / normally closed" },
        { value: "NO", label: "NO · stromlos geöffnet / normally open" },
      ]);
    }
    if (d.step === 2) {
      body = this._select(
        "temperature_mode",
        this.t("source"),
        c.temperature_mode,
        [
          {
            value: "manual",
            label: this.t(
              (c.source_kind ?? "st1820") === "st1820"
                ? "manual"
                : "primaryManual",
            ),
          },
          { value: "references", label: this.t("references") },
        ],
      );
      body += `<div class="form-grid">${this._field("manual_offset", this.t("offset"), c.manual_offset, { min: -10, max: 10, step: 0.1 })}${this._field("fallback_offset", this.t("fallbackOffset"), c.fallback_offset, { min: -10, max: 10, step: 0.1 })}</div><p class="subtle">${esc(this.t((c.source_kind ?? "st1820") === "st1820" ? "offsetHelp" : "softwareOffsetHelp"))}</p>`;
      body += sim
        ? this._field(
            "refCount",
            this.t("refCount"),
            c.references.length || 1,
            { min: 1, max: 20, step: 1 },
          )
        : this._select(
            "references",
            this.t("refSelect"),
            c.references,
            this._state.catalog.sensors.map((x) => ({
              value: x.entity_id,
              label: `${x.name} · ${x.entity_id}`,
            })),
            { multiple: true },
          );
      body += `<p class="notice">${esc(this.t("refHelp"))}</p>`;
    }
    if (d.step === 3) {
      const fields = [
        ["min_on", "minOn", 0, 1440],
        ["min_off", "minOff", 0, 1440],
        ["cold_tolerance", "cold", 0.05, 5],
        ["hot_tolerance", "hot", 0.05, 5],
        ["smoothing", "smoothing", 0, 60],
        ["max_age", "maxAge", 1, 1440],
        ["source_max_age", "sourceMaxAge", 1, 1440],
        ["min_target", "minTarget", 5, 35],
        ["max_target", "maxTarget", 5, 35],
        ["lease_seconds", "lease", 1 / 6, 24],
        ["renew_seconds", "renew", 0.5, 60],
      ];
      body = `<div class="form-grid">${fields
        .filter(
          ([key]) =>
            sim ||
            this._actorInfo(c)?.local_timeout !== false ||
            !["lease_seconds", "renew_seconds"].includes(key),
        )
        .map(([key, caption, min, max]) =>
          this._field(key, this.t(caption), c[key] / (SCALE[key] || 1), {
            min,
            max,
          }),
        )
        .join("")}${this._select(
        "target_step",
        this.t("step"),
        String(c.target_step),
        [0.1, 0.5, 1].map((v) => ({ value: String(v), label: String(v) })),
      )}</div><fieldset class="exercise-config"><legend>${this._tr("Ventilschutz", "Valve exercise")}</legend>
 ${this._check("valve_protection", this._tr("Nach 14 Tagen Stillstand für 5 Minuten öffnen", "Open for 5 minutes after 14 days closed"), c.valve_protection)}
 <small>${this._tr("Wirkt im Sommer und Winter bei eingeschalteter Zone. Der Schutzlauf fordert keine Wärme an.", "Runs in summer and winter while the zone is enabled. Exercise does not request heat.")}</small>
 ${!sim && this._actorInfo(c)?.local_timeout === false ? `<p class="notice">${this._tr("Ohne Gerätetimer muss Home Assistant erreichbar bleiben, um das Ventil wieder zu schließen.", "Without a device timer, Home Assistant must stay online to close the valve.")}</p>` : ""}</fieldset><details><summary>${esc(this.t("ventilation"))}</summary>${this._ventilationFields(c.ventilation ?? VENTILATION_DEFAULTS)}</details>`;
    }
    if (d.step === 4)
      body = `<p>${esc(this.t("checkText"))}</p>${this._state.mode === "control" ? `<p class="notice">${esc(this.t("controlSetup"))}</p>` : ""}<dl>${!sim ? `${this._primaryReview(c)}<div><dt>${esc(this.t("actuator"))}</dt><dd>${esc(this._state.catalog.actuators.find((x) => x.entity_id === c.actuator)?.name || c.actuator)}</dd></div>` : ""}<div><dt>${this.t("name")}</dt><dd>${esc(c.name)}</dd></div><div><dt>${this.t("polarity")}</dt><dd>${esc(c.polarity)}</dd></div><div><dt>${this.t("source")}</dt><dd>${esc(this.t(c.temperature_mode === "manual" ? ((c.source_kind ?? "st1820") === "st1820" ? "manual" : "primaryManual") : "references"))}</dd></div>${c.contacts?.length ? `<div><dt>${this._tr("Fensterkontakte", "Window contacts")}</dt><dd>${esc(c.contacts.join(", "))}</dd></div>` : ""}<div><dt>${this._tr("Ventilschutz", "Valve exercise")}</dt><dd>${this.t(c.valve_protection ? "on" : "off")}</dd></div><div><dt>${this.t("minOn")}</dt><dd>${c.min_on / 60}</dd></div><div><dt>${this.t("minOff")}</dt><dd>${c.min_off / 60}</dd></div>${!sim && this._actorInfo(c)?.local_timeout === false ? "" : `<div><dt>${this.t("lease")}</dt><dd>${c.lease_seconds / 3600}</dd></div>`}</dl>${this._actorNote(c)}<div class="notice">${esc(this.t("hardwareChecks"))}</div>`;
    const steps = ["zone", "hardware", "temperature", "regulation", "review"];
    const progress = `<ol class="steps">${steps.map((step, i) => `<li class="${i === d.step ? "current" : i < d.step ? "done" : ""}"><span>${i < d.step ? "✓" : i + 1}</span>${esc(this.t(step))}</li>`).join("")}</ol>`;
    return this._modal(
      this.t("wizard"),
      `${progress}<form id="wizardForm">${body}</form>`,
      `${this._button(d.step ? "wizard:back" : "cancel", this.t(d.step ? "back" : "cancel"))}${this._button(d.step === 4 ? "wizard:save" : "wizard:next", this.t(d.step === 4 ? (d.existing ? "save" : "create") : "next"), 'class="primary"')}`,
    );
  }
  _collectWizard(validate = true) {
    const form = this.shadowRoot.querySelector("#wizardForm");
    if (validate && !form.reportValidity()) return false;
    const data = new FormData(form),
      d = this._dialog,
      c = d.config;
    for (const [key, value] of data) {
      if (
        key === "contacts" ||
        key === "contact_pause" ||
        key === "valve_protection" ||
        key === "references" ||
        key === "refCount"
      )
        continue;
      if (key in c)
        c[key] =
          typeof DEFAULTS[key] === "number"
            ? Number(value) * (SCALE[key] || 1)
            : value;
    }
    if (
      validate &&
      d.step === 1 &&
      !this._state.simulation &&
      (!(c.source_kind === "sensor" ? c.temperature_sensor : c.thermostat) ||
        !c.actuator)
    ) {
      this._showError(this.t("required"));
      this._render();
      return false;
    }
    if (d.step === 1) {
      c.contacts = data.getAll("contacts");
      const extra = data.get("contact_id")?.trim();
      if (extra)
        c.contacts = [
          ...new Set([
            ...c.contacts.filter((x) => x !== "binary_sensor.virtual"),
            extra,
          ]),
        ];
      c.contact_pause = data.has("contact_pause");
      c.sync_target =
        c.source_kind === "st1820"
          ? true
          : c.source_kind === "climate"
            ? data.has("sync_target")
            : false;
      if (c.source_kind === "sensor") c.thermostat = "";
      else c.temperature_sensor = "";
    }
    if (d.step === 3) c.valve_protection = data.has("valve_protection");
    if (d.step === 3 && [...data].some(([key]) => key.startsWith("vent_")))
      c.ventilation = this._readVentilation(
        data,
        c.ventilation ?? VENTILATION_DEFAULTS,
      );
    if (d.step === 2) {
      c.references =
        c.temperature_mode === "manual"
          ? []
          : this._state.simulation
            ? Array.from(
                { length: Number(data.get("refCount")) },
                (_, i) => `sensor.hzp_sim_${c.id}_ref${i + 1}`,
              )
            : data.getAll("references");
      if (c.temperature_mode === "references" && !c.references.length) {
        this._showError(this.t("required"));
        this._render();
        return false;
      }
    }
    return true;
  }
  _ventilationFields(settings) {
    const c = { ...VENTILATION_DEFAULTS, ...settings };
    const fields = (keys) =>
      `<div class="form-grid">${keys
        .map((key) => {
          const [min, max, scale] = VENTILATION_FIELDS[key];
          return this._field(
            "vent_" + key,
            this.t("vent_" + key),
            c[key] / scale,
            {
              min: min / scale,
              max: max / scale,
              step: scale === 1 ? 0.1 : 0.5,
            },
          );
        })
        .join("")}</div>`;
    return `<p class="notice">${esc(this.t("ventHelp"))}</p>${["enabled", "auto_pause", "notifications", "reminder_enabled"].map((key) => this._check("vent_" + key, this.t("vent_" + key), c[key])).join("")}${fields(["notify_after", "remind_after"])}<details><summary>${esc(this.t("ventAdvanced"))}</summary>${this._check("vent_use_humidity", this.t("vent_use_humidity"), c.use_humidity)}${fields(Object.keys(VENTILATION_FIELDS).filter((key) => !["notify_after", "remind_after"].includes(key)))}</details><p class="subtle">${esc(this.t("ventBatteryHelp"))}</p>${this._button("ventilation:defaults", this.t("ventReset"))}`;
  }
  _readVentilation(data, current) {
    const c = { ...VENTILATION_DEFAULTS, ...current };
    for (const key of Object.keys(c))
      c[key] =
        typeof VENTILATION_DEFAULTS[key] === "boolean"
          ? data.has("vent_" + key)
          : data.has("vent_" + key)
            ? Number(data.get("vent_" + key)) * VENTILATION_FIELDS[key][2]
            : c[key];
    return c;
  }
  _notificationDialog() {
    const n = this._dialog.config;
    const content = `<form id="notificationForm">${this._check("enabled", this.t("enabled"), n.enabled)}${this._check("recovery", this.t("recovery"), n.recovery)}<p class="subtle">${esc(this.t("persistent"))}</p>
      ${this._select("targets", this.t("destinations"), n.targets, [...new Map(this._state.catalog.notify_targets.map((x) => [x.entity_id, { value: x.entity_id, label: x.name }])).values()], { multiple: true })}
      ${n.rules
        .map(
          (r, i) =>
            `<fieldset class="rule"><legend>${esc(this.t("rule"))} ${i + 1}</legend><div class="form-grid">${this._field(`name_${i}`, this.t("ruleName"), r.name, { type: "text" })}${this._field(`after_${i}`, this.t("after"), r.after / 60, { min: 0, max: 10080, step: 0.5 })}${this._select(
              `clock_${i}`,
              this.t("clock"),
              r.clock ?? "fault",
              [
                { value: "fault", label: this.t("faultClock") },
                { value: "lease", label: this.t("leaseClock") },
              ],
            )}${this._select(
              `zones_${i}`,
              this.t("zones"),
              r.zones ?? [],
              this._state.zones.map((z) => ({
                value: z.config.id,
                label: z.config.name,
              })),
              { multiple: true },
            )}</div><p class="subtle">${esc(this.t("scopeHelp"))}</p>${this._check(`enabled_${i}`, this.t("enabled"), r.enabled)}<div class="trigger-grid">${ISSUE_TYPES.map((issue) => this._check(`issue_${i}_${issue}`, this.l(issue), r.issues.includes(issue))).join("")}</div>${this._button(`rule:remove:${i}`, this.t("remove"), 'class="danger"')}</fieldset>`,
        )
        .join("")}
      ${this._button("rule:add", this.t("addRule"))}</form>`;
    return this._modal(
      this.t("notifications"),
      content,
      `${this._button("cancel", this.t("cancel"))}${this._button("notifications:save", this.t("save"), 'class="primary"')}`,
    );
  }
  _collectNotifications() {
    const form = this.shadowRoot.querySelector("#notificationForm");
    if (!form.reportValidity()) return false;
    const data = new FormData(form),
      n = this._dialog.config;
    n.enabled = data.has("enabled");
    n.recovery = data.has("recovery");
    n.targets = data.getAll("targets");
    n.rules.forEach((r, i) => {
      r.name = data.get(`name_${i}`);
      r.after = Number(data.get(`after_${i}`)) * 60;
      r.enabled = data.has(`enabled_${i}`);
      r.issues = ISSUE_TYPES.filter((issue) => data.has(`issue_${i}_${issue}`));
      r.clock = data.get(`clock_${i}`);
      r.zones = data.getAll(`zones_${i}`);
    });
    return true;
  }
  _close() {
    this._dialog = null;
    this._clearError();
    this._render();
  }
  async _click(event) {
    const button = event.target.closest("button[data-action]");
    if (!button || button.disabled || this._busy) return;
    const action = button.dataset.action;
    const [op, id] = action.split(":");
    if (op === "curve") {
      this._hidden ??= new Set();
      if (this._hidden.has(id)) this._hidden.delete(id);
      else this._hidden.add(id);
      this._render();
      return;
    }
    if (action === "csv") {
      const url = URL.createObjectURL(
        new Blob([historyCsv(this._rawPlot.samples)], {
          type: "text/csv;charset=utf-8",
        }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = "heatzone-" + this.zone.config.id + ".csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return;
    }
    if (action === "mode:save") {
      const f = this.shadowRoot.querySelector("#dialogForm");
      if (!f.reportValidity()) return;
      const data = new FormData(f),
        d = this._dialog;
      if (
        await this._request(
          d.kind,
          {
            enabled: data.has("enabled"),
            target: Number(data.get("target")),
            ...(d.kind === "frost"
              ? { zone_id: d.zone.config.id }
              : { group: data.get("group") }),
          },
          d.revision,
        )
      )
        this._close();
      return;
    }
    if (action === "import:confirm") {
      if (
        await this._request(
          "import_config",
          this._dialog.data,
          this._dialog.revision,
        )
      )
        this._close();
      return;
    }
    if (
      ["vacation", "frost", "diagnose", "copy", "up", "down", "trend"].includes(
        op,
      )
    ) {
      const z = this._state.zones.find((z) => z.config.id === id);
      if (!z && op !== "vacation") return;
      if (op === "trend") {
        this._selected = id;
        this._page = "history";
        this._historyZoom = null;
        if (this._compare === id) this._compare = "";
        this._render();
        this._loadHistory(true);
        return;
      }
      if (op === "up" || op === "down") {
        await this._request("target", {
          zone_id: id,
          value: Number(
            (
              (z.sync?.pending ?? z.state.target) +
              (op === "up" ? 1 : -1) * z.config.target_step
            ).toFixed(3),
          ),
        });
        return;
      }
      this._dialog =
        op === "copy"
          ? {
              kind: "wizard",
              existing: false,
              step: 0,
              revision: this._state.revision,
              config: copyZone(
                z.config,
                newId(),
                z.config.name.slice(0, 90) + this._tr(" Kopie", " copy"),
              ),
            }
          : { kind: op, zone: z, revision: this._state.revision };
      this._clearError();
      this._render();
      return;
    }
    if (action === "ventilation:defaults") {
      if (this._dialog?.kind === "wizard") {
        this._collectWizard(false);
        this._dialog.config.ventilation = structuredClone(VENTILATION_DEFAULTS);
      } else if (this._dialog?.kind === "ventilation")
        this._dialog.config = structuredClone(VENTILATION_DEFAULTS);
      this._clearError();
      this._render();
      return;
    }
    if (action === "ventilation:save") {
      const form = this.shadowRoot.querySelector("#ventilationForm");
      if (!form.reportValidity()) return;
      const d = this._dialog,
        settings = this._readVentilation(new FormData(form), d.config);
      if (
        await this._request(
          "ventilation",
          { zone_id: d.zoneId, settings },
          d.revision,
        )
      )
        this._close();
      return;
    }
    if (action.startsWith("ventilation:")) {
      const z = this._state.zones.find((z) => z.config.id === action.slice(12));
      if (!z) return;
      this._dialog = {
        kind: "ventilation",
        zoneId: z.config.id,
        config: structuredClone(z.config.ventilation ?? VENTILATION_DEFAULTS),
        revision: this._state.revision,
      };
      this._render();
      return;
    }
    if (
      [
        "history:zoom-in",
        "history:zoom-out",
        "history:zoom-reset",
        "history:pan-left",
        "history:pan-right",
      ].includes(action)
    ) {
      if (action === "history:zoom-reset") this._historyZoom = null;
      else if (this._plot && this._historyBase) {
        const view = action.includes("pan-")
          ? panHistory(
              this._plot,
              this._historyBase,
              action.endsWith("left") ? -1 : 1,
            )
          : zoomHistory(
              this._plot,
              this._historyBase,
              action.endsWith("in") ? 0.5 : 2,
              this._chartHoverTime,
            );
        if (view) this._historyZoom = { ...view, key: this._historyKey() };
      }
      this._chartActive = false;
      this._render();
      return;
    }
    if (action.startsWith("history:")) {
      if (action === "history:previous" || action === "history:next") {
        this._historyZoom = null;
        this._chartActive = false;
      }
      if (action === "history:previous") this._historyOffset--;
      if (action === "history:next")
        this._historyOffset = Math.min(0, this._historyOffset + 1);
      this._render();
      await this._loadHistory(true);
      return;
    }
    if (action === "menu") {
      this.dispatchEvent(
        new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }),
      );
      return;
    }
    if (action === "cancel") {
      this._close();
      return;
    }
    if (action === "retry") {
      this._clearError();
      await this._refresh();
      return;
    }
    if (action.startsWith("page:")) {
      const page = action.split(":")[1];
      this._page = page === "zones" ? "overview" : page;
      this._render();
      if (this._page === "history") await this._loadHistory();
      else if (this._page === "overview") this._loadOverview();
      return;
    }
    if (action === "add" || action.startsWith("edit:")) {
      const z =
        action === "add"
          ? null
          : this._state.zones.find((z) => z.config.id === action.slice(5));
      if (
        z &&
        (z.state.opened !== false ||
          z.execution?.status === "error" ||
          z.inputs?.actuator_online === false) &&
        this._state.controls_allowed
      ) {
        this._showError(this.t("editDisabled"), 15000);
        this._render();
        return;
      }
      this._dialog = {
        kind: "wizard",
        step: 0,
        existing: !!z,
        revision: this._state.revision,
        config: z
          ? structuredClone(z.config)
          : { ...structuredClone(DEFAULTS), id: newId(), references: [] },
      };
      this._clearError();
      this._render();
      return;
    }
    if (action.startsWith("live:")) {
      this._selected = action.slice(5);
      this._page = "live";
      this._render();
      return;
    }
    if (action === "wizard:next" || action === "wizard:back") {
      if (!this._collectWizard()) return;
      this._dialog.step += action.endsWith("next") ? 1 : -1;
      this._clearError();
      this._render();
      return;
    }
    if (action === "wizard:save") {
      const d = this._dialog;
      if (!this._collectWizard()) return;
      if (await this._request("save_zone", d.config, d.revision)) this._close();
      return;
    }
    if (action === "delete:confirm") {
      if (
        await this._request(
          "delete_zone",
          { zone_id: this._dialog.zoneId },
          this._dialog.revision,
        )
      )
        this._close();
      return;
    }
    if (action.startsWith("delete:")) {
      const z = this._state.zones.find((z) => z.config.id === action.slice(7));
      if (
        (z.state.opened !== false ||
          z.execution?.status === "error" ||
          z.inputs?.actuator_online === false) &&
        this._state.controls_allowed
      ) {
        this._showError(this.t("editDisabled"), 15000);
        this._render();
        return;
      }
      this._dialog = {
        kind: "delete",
        zoneId: z.config.id,
        revision: this._state.revision,
      };
      this._render();
      return;
    }
    if (action.startsWith("enable:")) {
      const z = this._state.zones.find((z) => z.config.id === action.slice(7));
      if (!z || !this._state.controls_allowed) return;
      this._pendingZone = z.config.id;
      this._render();
      try {
        await this._request("enable", {
          zone_id: z.config.id,
          value: !z.state.enabled,
        });
      } finally {
        this._pendingZone = null;
        this._render();
      }
      return;
    }
    if (action === "summer") {
      await this._request("summer", { value: !this._state.summer });
      return;
    }
    if (action === "sim") {
      this._dialog = { kind: "sim", revision: this._state.revision };
      this._render();
      return;
    }
    if (action === "sim:save") {
      const f = this.shadowRoot.querySelector("#dialogForm");
      if (!f.reportValidity()) return;
      const data = new FormData(f),
        z = this.zone;
      const values = {
        wall: Number(data.get("wall")),
        ...(this._sourceHasTarget(z.config)
          ? { target: Number(data.get("target")) }
          : {}),
        humidity: Number(data.get("humidity")),
        wall_online: data.has("wall_online"),
        actuator_online: data.has("actuator_online"),
        ...(this._simulatedContact(z.config)
          ? { contact_open: data.has("contact_open") }
          : {}),
        references: {},
      };
      z.config.references.forEach(
        (ref, i) =>
          (values.references[ref] = data.has(`fail_${i}`)
            ? null
            : Number(data.get(`ref_${i}`))),
      );
      if (
        await this._request(
          "simulation_input",
          { zone_id: z.config.id, values },
          this._dialog.revision,
        )
      )
        this._close();
      return;
    }
    if (action === "pause") {
      await this._request("pause", { value: !this._state.paused });
      return;
    }
    if (action.startsWith("advance:")) {
      await this._request("advance", { seconds: Number(action.slice(8)) });
      return;
    }
    if (action === "notifications:edit") {
      this._dialog = {
        kind: "notifications",
        config: structuredClone(this._state.notifications),
        revision: this._state.revision,
      };
      this._render();
      return;
    }
    if (action === "rule:add" || action.startsWith("rule:remove:")) {
      if (!this._collectNotifications()) return;
      if (action === "rule:add")
        this._dialog.config.rules.push({
          id: newId(),
          name: this.t("rule"),
          after: 900,
          issues: ["no_temperature"],
          enabled: true,
        });
      else this._dialog.config.rules.splice(Number(action.slice(12)), 1);
      this._render();
      return;
    }
    if (action === "notifications:save") {
      if (!this._collectNotifications()) return;
      if (
        await this._request(
          "notifications",
          this._dialog.config,
          this._dialog.revision,
        )
      )
        this._close();
      return;
    }
    if (action === "test_notification") {
      this._testResult = "";
      if (await this._request("test_notification"))
        this._testResult = this._state.simulation
          ? this._tr(
              "Im Ereignisprotokoll gespeichert.",
              "Logged in simulation.",
            )
          : this._tr(
              "Home Assistant hat den Test angenommen. Bitte am Ziel prüfen.",
              "Home Assistant accepted the test. Check the destination.",
            );
      this._render();
      return;
    }
    if (action === "export") {
      const data = structuredClone(this._state.configuration) ?? {
        schema: 1,
        zones: this._state.zones.map((z) => z.config),
        summer: this._state.summer,
        notifications: this._state.notifications,
        preferences: Object.fromEntries(
          this._state.zones.map((z) => [
            z.config.id,
            { target: z.state.target, enabled: z.state.enabled },
          ]),
        ),
      };
      delete data.exercise_remaining;
      delete data.exercise_in_progress;
      delete data.statistics;
      delete data.calibrations;
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = "heatzone-pilot-config.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  }
}

if (!customElements.get("heatzone-pilot-panel"))
  customElements.define("heatzone-pilot-panel", HeatZonePilotPanel);
