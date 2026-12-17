/**
 * Weeronline weather card: current weather and forecasts of a Weeronline
 * weather entity, shown with the Infoplaza weather icons.
 *
 * Branding follows the Weeronline guidelines on the Dataplatform: the white
 * logo on the brand blue (#0282EB), and the Open Sans typeface.
 *
 * The integration serves this file and the icons under /weeronline and loads
 * the card in the frontend, so no dashboard resource needs to be added.
 */

const ICON_URL = "/weeronline/icons";
const LOGO_URL = "/weeronline/brand/weeronline-logo-white.svg";

const DEFAULTS = {
  show_current: true,
  show_hourly: true,
  hours: 8,
  show_daily: true,
  days: 5,
  icon_theme: "auto",
};

const iconUrl = (code, dark) =>
  code ? `${ICON_URL}/${dark ? "dark" : "light"}/${code}.svg` : null;

const escapeHtml = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );

class WeeronlineWeatherCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._forecasts = { hourly: null, daily: null };
    this._unsubscribe = {};
  }

  setConfig(config) {
    if (!config.entity || !config.entity.startsWith("weather.")) {
      throw new Error("Set 'entity' to a Weeronline weather entity");
    }
    const entityChanged = this._config?.entity !== config.entity;
    this._config = { ...DEFAULTS, ...config };
    if (entityChanged) {
      this._unsubscribeAll();
      this._forecasts = { hourly: null, daily: null };
    }
    this._subscribe();
    this._render();
  }

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    this._subscribe();
    const entity = this._config?.entity;
    if (
      !previous ||
      previous.states[entity] !== hass.states[entity] ||
      previous.themes?.darkMode !== hass.themes?.darkMode ||
      previous.locale !== hass.locale
    ) {
      this._render();
    }
  }

  connectedCallback() {
    this._subscribe();
  }

  disconnectedCallback() {
    this._unsubscribeAll();
  }

  getCardSize() {
    const c = this._config ?? DEFAULTS;
    // The brand bar with the logo is always shown.
    return 1 + (c.show_current ? 3 : 0) + (c.show_hourly ? 2 : 0) + (c.show_daily ? c.days : 0);
  }

  // -- forecast subscriptions ---------------------------------------------

  _wanted() {
    const c = this._config;
    return [
      ...(c?.show_hourly ? ["hourly"] : []),
      ...(c?.show_daily ? ["daily"] : []),
    ];
  }

  _subscribe() {
    if (!this._hass || !this._config || !this.isConnected) return;
    const wanted = this._wanted();
    for (const type of Object.keys(this._unsubscribe)) {
      if (!wanted.includes(type)) this._unsubscribeType(type);
    }
    for (const type of wanted) {
      if (this._unsubscribe[type]) continue;
      this._unsubscribe[type] = this._hass.connection
        .subscribeMessage(
          (event) => {
            this._forecasts[type] = event.forecast ?? [];
            this._render();
          },
          {
            type: "weather/subscribe_forecast",
            forecast_type: type,
            entity_id: this._config.entity,
          }
        )
        .catch((err) => {
          delete this._unsubscribe[type];
          console.error("Weeronline card: forecast subscription failed", err);
        });
    }
  }

  _unsubscribeType(type) {
    const unsub = this._unsubscribe[type];
    delete this._unsubscribe[type];
    unsub?.then((fn) => fn?.()).catch(() => {});
  }

  _unsubscribeAll() {
    for (const type of Object.keys(this._unsubscribe)) this._unsubscribeType(type);
  }

  // -- helpers -------------------------------------------------------------

  _dark() {
    const theme = this._config.icon_theme;
    if (theme === "light") return false;
    if (theme === "dark") return true;
    return Boolean(this._hass.themes?.darkMode);
  }

  _format(options, date) {
    return new Intl.DateTimeFormat(this._hass.locale?.language ?? "en", {
      timeZone: this._hass.config?.time_zone,
      ...options,
    }).format(date);
  }

  _attr(stateObj, attribute) {
    const value = stateObj.attributes[attribute];
    if (value === undefined || value === null) return null;
    return this._hass.formatEntityAttributeValue
      ? this._hass.formatEntityAttributeValue(stateObj, attribute)
      : String(value);
  }

  _attrName(stateObj, attribute) {
    return this._hass.formatEntityAttributeName
      ? this._hass.formatEntityAttributeName(stateObj, attribute)
      : attribute;
  }

  _round(value) {
    return typeof value === "number" ? Math.round(value) : "–";
  }

  _icon(code, condition, size, dark = this._dark()) {
    const src = iconUrl(code, dark);
    return src
      ? `<img class="icon" style="width:${size}px;height:${size}px" src="${src}" alt="${escapeHtml(condition)}">`
      : `<div class="icon" style="width:${size}px;height:${size}px"></div>`;
  }

  // -- rendering -----------------------------------------------------------

  _render() {
    if (!this._config || !this._hass) return;
    const stateObj = this._hass.states[this._config.entity];
    if (!stateObj) {
      this.shadowRoot.innerHTML = `${STYLE}<ha-card><div class="warning">${escapeHtml(
        `Entity not found: ${this._config.entity}`
      )}</div></ha-card>`;
      return;
    }
    const sections = [this._renderBrand(stateObj)];
    if (this._config.show_hourly) sections.push(this._renderHourly(stateObj));
    if (this._config.show_daily) sections.push(this._renderDaily(stateObj));

    this.shadowRoot.innerHTML = `${STYLE}<ha-card>${sections.join("")}</ha-card>`;
    this.shadowRoot.querySelector(".current")?.addEventListener("click", () => {
      this.dispatchEvent(
        new CustomEvent("hass-more-info", {
          bubbles: true,
          composed: true,
          detail: { entityId: this._config.entity },
        })
      );
    });
  }

  /** The blue brand area: logo, title and the current weather. */
  _renderBrand(stateObj) {
    const title = this._config.title
      ? `<div class="title">${escapeHtml(this._config.title)}</div>`
      : "";
    return `
      <div class="brand">
        <div class="brand-bar">
          <img class="logo" src="${LOGO_URL}" alt="Weeronline">
          ${title}
        </div>
        ${this._config.show_current ? this._renderCurrent(stateObj) : ""}
      </div>`;
  }

  _renderCurrent(stateObj) {
    const a = stateObj.attributes;
    const unavailable = stateObj.state === "unavailable" || stateObj.state === "unknown";
    const condition = this._hass.formatEntityState
      ? this._hass.formatEntityState(stateObj)
      : stateObj.state;
    const name = this._config.name ?? a.friendly_name ?? "";
    const details = ["apparent_temperature", "humidity", "wind_speed"]
      .map((key) => {
        const value = this._attr(stateObj, key);
        return value === null
          ? ""
          : `<div><span class="label">${escapeHtml(this._attrName(stateObj, key))}</span> ${escapeHtml(value)}</div>`;
      })
      .join("");
    return `
      <div class="current">
        ${this._icon(unavailable ? null : a.icon_code, condition, 72, true)}
        <div class="main">
          <div class="temp">${
            typeof a.temperature === "number"
              ? `${escapeHtml(a.temperature)}<span class="unit">${escapeHtml(a.temperature_unit ?? "")}</span>`
              : "–"
          }</div>
          <div class="condition">${escapeHtml(condition)}</div>
          <div class="name">${escapeHtml(name)}</div>
        </div>
        <div class="details">${details}</div>
      </div>`;
  }

  _renderHourly(stateObj) {
    const items = this._forecasts.hourly;
    if (items === null) return `<div class="section loading"></div>`;
    // The API can include hours that already passed.
    const from = Date.now() - 60 * 60 * 1000;
    const hours = items
      .filter((f) => new Date(f.datetime).getTime() > from)
      .slice(0, this._config.hours);
    if (!hours.length) return "";
    return `
      <div class="section hourly">${hours
        .map((f) => {
          const time = this._format({ hour: "2-digit", minute: "2-digit" }, new Date(f.datetime));
          const rain =
            typeof f.precipitation_probability === "number" && f.precipitation_probability >= 10
              ? `${Math.round(f.precipitation_probability)}%`
              : "";
          return `
            <div class="hour">
              <div class="time">${escapeHtml(time)}</div>
              ${this._icon(f.icon_code, f.condition, 36)}
              <div class="value">${this._round(f.temperature)}°</div>
              <div class="rain">${rain}</div>
            </div>`;
        })
        .join("")}</div>`;
  }

  _renderDaily(stateObj) {
    const items = this._forecasts.daily;
    if (items === null) return `<div class="section loading"></div>`;
    const days = items.slice(0, this._config.days);
    if (!days.length) return "";
    const unit = stateObj.attributes.precipitation_unit ?? "";
    return `
      <div class="section daily">${days
        .map((f) => {
          const day = this._format({ weekday: "short" }, new Date(f.datetime));
          const rain =
            typeof f.precipitation === "number" && f.precipitation >= 0.1
              ? `${f.precipitation} ${unit}`
              : "";
          return `
            <div class="day">
              <div class="weekday">${escapeHtml(day)}</div>
              ${this._icon(f.icon_code, f.condition, 32)}
              <div class="rain">${escapeHtml(rain)}</div>
              <div class="temps"><span class="high">${this._round(f.temperature)}°</span><span class="low">${this._round(f.templow)}°</span></div>
            </div>`;
        })
        .join("")}</div>`;
  }

  // -- dashboard editor ----------------------------------------------------

  static getStubConfig(hass) {
    const entity =
      Object.keys(hass.states).find(
        (id) => id.startsWith("weather.") && hass.entities?.[id]?.platform === "weeronline"
      ) ?? Object.keys(hass.states).find((id) => id.startsWith("weather."));
    return { entity: entity ?? "" };
  }

  static getConfigForm() {
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { filter: { domain: "weather", integration: "weeronline" } } },
        },
        { name: "title", selector: { text: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            { name: "show_current", selector: { boolean: {} } },
            { name: "show_hourly", selector: { boolean: {} } },
            { name: "show_daily", selector: { boolean: {} } },
            {
              name: "icon_theme",
              selector: {
                select: {
                  mode: "dropdown",
                  options: [
                    { value: "auto", label: "Auto (follow theme)" },
                    { value: "light", label: "Light background" },
                    { value: "dark", label: "Dark background" },
                  ],
                },
              },
            },
            { name: "hours", selector: { number: { min: 1, max: 48, mode: "box" } } },
            { name: "days", selector: { number: { min: 1, max: 10, mode: "box" } } },
          ],
        },
      ],
      computeLabel: (schema) =>
        ({
          entity: "Weather entity",
          title: "Title",
          show_current: "Show current weather",
          show_hourly: "Show hourly forecast",
          show_daily: "Show daily forecast",
          icon_theme: "Icons",
          hours: "Hours",
          days: "Days",
        })[schema.name],
    };
  }
}

const STYLE = `
<style>
  :host {
    --weeronline-blue: #0282eb;
    --weeronline-font: "Open Sans", var(--ha-font-family-body, sans-serif);
  }
  ha-card { overflow: hidden; font-family: var(--weeronline-font); }
  .warning { padding: 16px; color: var(--error-color); }
  .icon { display: block; flex: none; }

  /* Brand area: white on Weeronline blue, in light and dark themes alike. */
  .brand { background: var(--weeronline-blue); color: #fff; }
  .brand-bar {
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px; padding: 12px 16px 0;
  }
  .brand-bar:last-child { padding-bottom: 12px; }
  .logo { height: 22px; width: auto; display: block; }
  .title { font-weight: 600; font-size: 1.05em; text-align: right; }
  .current {
    display: flex; align-items: center; gap: 16px;
    padding: 8px 16px 16px; cursor: pointer;
  }
  .main { flex: 1; min-width: 0; }
  .temp { font-size: 2.6em; font-weight: 300; line-height: 1; }
  .unit { font-size: 0.45em; font-weight: 400; vertical-align: top; margin-left: 2px; }
  .condition { margin-top: 4px; font-weight: 600; }
  .name, .details { opacity: 0.85; font-size: 0.9em; }
  .details { text-align: right; line-height: 1.6; }
  .label { opacity: 0.8; }

  /* Forecasts: on the card background, following the theme. */
  .section { padding: 8px 16px; }
  .section + .section { border-top: 1px solid var(--divider-color); }
  .loading { min-height: 40px; }
  .time, .low { color: var(--secondary-text-color); }
  .rain { color: var(--weeronline-blue); font-size: 0.85em; min-height: 1.2em; }
  .hourly { display: flex; gap: 4px; overflow-x: auto; scrollbar-width: thin; }
  .hour {
    flex: 1 0 48px; display: flex; flex-direction: column;
    align-items: center; gap: 2px; font-size: 0.9em;
    color: var(--primary-text-color);
  }
  .daily { display: flex; flex-direction: column; }
  .day {
    display: grid; grid-template-columns: 3.5em 40px 1fr auto;
    align-items: center; gap: 8px; padding: 2px 0;
  }
  .weekday { color: var(--primary-text-color); text-transform: capitalize; font-weight: 600; }
  .temps { display: flex; gap: 8px; }
  .high { color: var(--primary-text-color); font-weight: 600; }
  .temps span { min-width: 2.2em; text-align: right; }
</style>`;

if (!customElements.get("weeronline-weather-card")) {
  customElements.define("weeronline-weather-card", WeeronlineWeatherCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "weeronline-weather-card",
  name: "Weeronline weather",
  description: "Current weather and forecasts with the Infoplaza weather icons.",
  preview: true,
  documentationURL: "https://github.com/maartenverheul/ha-weeronline",
});
