/*
 * Rentabilité solaire — carte Lovelace livrée avec l'intégration solar_payback.
 * Aucune configuration requise : la carte trouve seule les entités.
 *
 *   type: custom:solar-payback-card
 *   show_curve: false        # courbe d'amortissement
 *   show_investments: false  # par investissement
 *   show_batteries: false    # batteries
 *   show_monthly: false      # bilan mensuel
 *   show_energy: false       # autoconsommation et autoproduction
 */
const SP_VERSION = "1.0.4";
const SP_DOMAIN = "solar_payback";
const HELP_KEYS = ["summary", "curve", "investments", "batteries", "monthly", "energy", "estimated"];
const BLOCKS = ["show_curve", "show_investments", "show_batteries", "show_monthly", "show_energy"];
const COLORS = ["#f5a623", "#26c6a8", "#4a90d9", "#ab47bc", "#ef5350", "#8d6e63", "#66bb6a", "#ffa726"];

const SP_I18N = {
  fr: {
    title: "Rentabilité solaire",
    total: "Gains depuis la mise en service",
    payback: "Amortissement", by: "amorti vers", provisional: "provisoire", notYet: "pas d'estimation", paid: "amorti",
    solarKwh: "kWh solaire", gridKwh: "kWh réseau", now: "en ce moment",
    today: "Aujourd'hui", month: "Ce mois", year: "Cette année", net: "Coût net",
    curve: "Courbe d'amortissement", gains: "Gains cumulés", costs: "Investissements", projection: "Projection",
    investments: "Par investissement", cost: "Coût net", earned: "Gains", date: "Date", kwh: "€/kWh",
    batteries: "Batteries", eff: "Rendement", cycles: "Cycles", storage: "Coût de stockage", wear: "Usure par kWh", delivered: "kWh restitué", gain: "Gain net",
    overestimated: "surestimé (compteurs internes)",
    monthly: "Bilan mensuel", months12: "12 mois", months24: "24 mois",
    energy: "Énergie", selfCons: "Autoconsommation", selfSuff: "Autoproduction",
    energyLine: "{a} % de la production est consommée sur place ; {b} % de la consommation est couverte par le solaire et les batteries.",
    estimated: "estimé", recalc: "Recalcul du passé", notFound: "Rentabilité solaire introuvable. Vérifiez que l'intégration est configurée.",
    kinds: { solar: "Solaire", battery: "Batterie", router: "Routeur ECS", other: "Autre", extension: "Extension" },
    ed: { name: "Titre", show_curve: "Courbe d'amortissement", show_investments: "Par investissement", show_batteries: "Batteries",
          show_monthly: "Bilan mensuel", show_energy: "Énergie" },
    info: "Explication",
    help: {
      summary: "Les gains comptent l'électricité que l'installation vous a évité d'acheter, au prix de chaque heure, plus le surplus revendu. Les prix viennent d'une intégration de tarifs, d'une entité prix ou de votre grille. La date d'amortissement prolonge les gains des 12 derniers mois avec la hausse des prix réglée ; elle reste « provisoire » la première année, faute d'une année complète.",
      curve: "En plein : les gains cumulés. En escalier : ce que vous avez investi, avec un palier à chaque achat ou remplacement. En pointillé : la projection, qui suppose la hausse des prix réglée et la perte de rendement des panneaux. L'amortissement est atteint quand les gains croisent l'escalier.",
      investments: "Chaque investissement est amorti séparément, à partir de sa date. Ajouter une batterie peut reculer la date globale : son coût arrive d'un coup, ses gains viennent au fil des ans. Touchez une ligne pour corriger sa date ou son coût dans Configurer.",
      batteries: "Rendement mesuré côté prise : ce qui ressort vers la maison pour ce qui est entré. Coût de stockage : le prix de la batterie réparti sur les kWh qu'elle rendra à son rythme actuel ; il monte quand elle sert peu. Usure par kWh : ce que coûte un kWh restitué de plus, sur les cycles garantis ; c'est elle qu'un pilote d'énergie peut lire. Un gain négatif veut dire que stocker rapporte moins que revendre, ou que les recharges en heures creuses coûtent trop.",
      monthly: "Les gains de chaque mois, par investissement. Quand un prix passé est corrigé (dans l'intégration de tarifs ou dans votre grille), les mois touchés sont recalculés.",
      energy: "Autoconsommation : la part de la production utilisée sur place. Autoproduction : la part de votre consommation couverte par le solaire et les batteries. Sur les 12 derniers mois.",
      estimated: "« Estimé » : une partie du chiffre vient d'une hypothèse. Report d'avant Home Assistant, part solaire de la charge sans les capteurs de provenance, production répartie au prorata des kWc, prix manquant remplacé par le plus proche connu, ou part d'une extension de batterie.",
    },
  },
  en: {
    title: "Solar payback",
    total: "Savings since commissioning",
    payback: "Payback", by: "paid back around", provisional: "provisional", notYet: "no estimate", paid: "paid back",
    solarKwh: "solar kWh", gridKwh: "grid kWh", now: "right now",
    today: "Today", month: "This month", year: "This year", net: "Net cost",
    curve: "Payback curve", gains: "Cumulative savings", costs: "Investments", projection: "Projection",
    investments: "By investment", cost: "Net cost", earned: "Savings", date: "Date", kwh: "€/kWh",
    batteries: "Batteries", eff: "Efficiency", cycles: "Cycles", storage: "Storage cost", wear: "Wear per kWh", delivered: "delivered kWh", gain: "Net gain",
    overestimated: "overestimated (internal meters)",
    monthly: "Monthly results", months12: "12 months", months24: "24 months",
    energy: "Energy", selfCons: "Self-consumption", selfSuff: "Self-sufficiency",
    energyLine: "{a} % of the production is used on site; {b} % of the consumption is covered by solar and the batteries.",
    estimated: "estimated", recalc: "Recalculating the past", notFound: "Solar payback not found. Make sure the integration is set up.",
    kinds: { solar: "Solar", battery: "Battery", router: "Hot water router", other: "Other", extension: "Extension" },
    ed: { name: "Title", show_curve: "Payback curve", show_investments: "By investment", show_batteries: "Batteries",
          show_monthly: "Monthly results", show_energy: "Energy" },
    info: "Explanation",
    help: {
      summary: "Savings count the electricity the installation spared you from buying, at each hour's price, plus the surplus sold. Prices come from a tariff integration, a price entity or your grid. The payback date extends the last 12 months' savings with the price rise set; it stays \"provisional\" during the first year, for lack of a full year.",
      curve: "Solid: cumulative savings. Steps: what you invested, with a step at each purchase or replacement. Dotted: the projection, assuming the price rise set and the panels' output loss. Payback is reached when the savings cross the steps.",
      investments: "Each investment is paid back separately, from its own date. Adding a battery can push the overall date back: its cost comes at once, its savings over the years. Tap a line to correct its date or cost in Configure.",
      batteries: "Efficiency measured at the plug: what comes out to the house for what went in. Storage cost: the battery price spread over the kWh it will deliver at its current pace; it rises when the battery is little used. Wear per kWh: what one more delivered kWh costs, over the guaranteed cycles; this is the one an energy controller can read. A negative gain means storing earns less than selling, or that off-peak recharges cost too much.",
      monthly: "Each month's savings, by investment. When a past price is corrected (in the tariff integration or in your grid), the months concerned are recalculated.",
      energy: "Self-consumption: the share of the production used on site. Self-sufficiency: the share of your consumption covered by solar and the batteries. Over the last 12 months.",
      estimated: "\"Estimated\": part of the figure comes from an assumption. Figures carried over from before Home Assistant, solar share of the charge without the provenance sensors, production shared by peak power, a missing price replaced by the nearest known one, or a battery extension's share.",
    },
  },
};

const spNum = (v) => {
  const n = parseFloat(v);
  return isNaN(n) ? null : n;
};
const spEsc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class SolarPaybackCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("solar-payback-card-editor");
  }
  static getStubConfig() {
    return {};
  }
  setConfig(config) {
    this._config = { ...(config || {}) };
    this._sig = null;
    this._months = this._months || 12;
    if (this._hass) this._render();
  }
  set hass(hass) {
    this._hass = hass;
    this._render();
  }
  getCardSize() {
    return 6;
  }
  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }
  get _lang() {
    return (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
  }
  get _t() {
    return SP_I18N[this._lang] || SP_I18N.en;
  }
  _nf(v, d = 0) {
    return new Intl.NumberFormat(this._hass.locale?.language || this._lang, { minimumFractionDigits: d, maximumFractionDigits: d }).format(v);
  }
  _money(v, d = 0) {
    const cur = this._sum?.currency || "EUR";
    try {
      return new Intl.NumberFormat(this._hass.locale?.language || this._lang, { style: "currency", currency: cur, minimumFractionDigits: d, maximumFractionDigits: d }).format(v);
    } catch (e) {
      return `${this._nf(v, d)} ${cur}`;
    }
  }
  _date(iso, long = false) {
    if (!iso) return "—";
    const opts = long ? { month: "long", year: "numeric" } : { day: "2-digit", month: "2-digit", year: "numeric" };
    return new Intl.DateTimeFormat(this._hass.locale?.language || this._lang, opts).format(new Date(iso));
  }

  /* entités de l'intégration, par translation_key */
  _resolve() {
    const all = Object.values(this._hass.entities || {}).filter((e) => e.platform === SP_DOMAIN);
    const total = all.find((e) => e.translation_key === "savings_total" && this._hass.states[e.entity_id]?.attributes?.summary);
    if (!total) return null;
    const dev = total.device_id;
    const byKey = {};
    for (const e of all) if (e.device_id === dev) byKey[e.translation_key] = e.entity_id;
    const perInv = {};
    for (const e of all) {
      if (e.device_id === dev) continue;
      (perInv[e.device_id] = perInv[e.device_id] || {})[e.translation_key] = e.entity_id;
    }
    return { total: total.entity_id, byKey, perInv, all };
  }
  _state(id) {
    return id ? this._hass.states[id] : undefined;
  }
  _val(key) {
    const s = this._state(this._ents.byKey[key]);
    return s ? spNum(s.state) : null;
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._ents = this._resolve();
    if (!this._ents) {
      this.shadowRoot.innerHTML = `<style>${SP_STYLE}</style><ha-card class="empty">${spEsc(this._t.notFound)}</ha-card>`;
      return;
    }
    const st = this._state(this._ents.total);
    const sig = `${st.last_updated}|${this._lang}|${this._months}|${this._state(this._ents.byKey.grid_price_now)?.state}`;
    if (sig === this._sig) return;
    this._sig = sig;
    this._sum = st.attributes.summary || {};
    const t = this._t;
    const c = this._config;
    const ib = (k) => `<button class="ib" data-help="${k}" title="${spEsc(t.info)}" aria-label="${spEsc(t.info)}" aria-expanded="${this._open === k}">i</button>`;
    const hp = (k) => `<div class="help ${this._open === k ? "show" : ""}" data-for="${k}" role="note">${spEsc(t.help[k])}</div>`;
    const html = `
      <style>${SP_STYLE}</style>
      <ha-card>
        <div class="head"><span class="title">${spEsc(c.name || t.title)}</span></div>
        ${this._sum.progress != null ? `<div class="prog"><span>${spEsc(t.recalc)} · ${this._nf(this._sum.progress, 0)} %</span><i style="width:${this._sum.progress}%"></i></div>` : ""}
        ${this._summary(ib, hp)}
        ${c.show_curve ? this._curve(ib, hp) : ""}
        ${c.show_investments ? this._invs(ib, hp) : ""}
        ${c.show_batteries ? this._bats(ib, hp) : ""}
        ${c.show_monthly ? this._monthly(ib, hp) : ""}
        ${c.show_energy ? this._energy(ib, hp) : ""}
      </ha-card>`;
    this.shadowRoot.innerHTML = html;
    this._wire();
  }

  _est(on, ib) {
    return on ? `<span class="est">${spEsc(this._t.estimated)}${ib("estimated")}</span>` : "";
  }

  /* ---- Synthèse */
  _summary(ib, hp) {
    const t = this._t;
    const total = this._val("savings_total");
    const prog = this._val("payback_progress");
    const dateSt = this._state(this._ents.byKey.payback_date);
    const prov = dateSt?.attributes?.provisional;
    const invs = this._sum.investments || [];
    const solar = invs.find((x) => x.kind === "solar");
    const grid = this._val("grid_price_now");
    const estimated = this._state(this._ents.total)?.attributes?.estimated;
    const pct = Math.max(0, Math.min(100, prog ?? 0));
    let dateTxt = t.notYet;
    if (prog !== null && prog >= 100) dateTxt = t.paid;
    else if (dateSt && !["unknown", "unavailable"].includes(dateSt.state)) dateTxt = `${t.by} ${this._date(dateSt.state, true)}${prov ? ` (${t.provisional})` : ""}`;
    const kwh = solar?.energy_cost_lifetime;
    return `
      <div class="block" data-more="savings_total">
        <div class="bt">${spEsc(t.total)}${ib("summary")}</div>${hp("summary")}
        <div class="big">${total !== null ? this._money(total) : "—"} ${this._est(estimated, ib)}</div>
        ${hp("estimated")}
        <div class="gauge"><i style="width:${pct}%"></i></div>
        <div class="row"><span>${spEsc(t.payback)} ${prog !== null ? this._nf(prog, 0) + " %" : "—"}</span><b>${spEsc(dateTxt)}</b></div>
        <div class="tiles">
          <div><span>${spEsc(t.today)}</span><b>${this._val("savings_today") !== null ? this._money(this._val("savings_today"), 2) : "—"}</b></div>
          <div><span>${spEsc(t.month)}</span><b>${this._val("savings_month") !== null ? this._money(this._val("savings_month"), 2) : "—"}</b></div>
          <div><span>${spEsc(t.year)}</span><b>${this._val("savings_year") !== null ? this._money(this._val("savings_year")) : "—"}</b></div>
          <div><span>${spEsc(t.net)}</span><b>${this._val("net_cost") !== null ? this._money(this._val("net_cost")) : "—"}</b></div>
        </div>
        ${kwh != null || grid !== null ? `<div class="cmp">
          ${kwh != null ? `<span><ha-icon icon="mdi:solar-power"></ha-icon>${spEsc(t.solarKwh)} <b>${this._nf(kwh, 3)} €</b></span>` : ""}
          ${grid !== null ? `<span><ha-icon icon="mdi:transmission-tower"></ha-icon>${spEsc(t.gridKwh)} <b>${this._nf(grid, 3)} €</b> ${spEsc(t.now)}</span>` : ""}
        </div>` : ""}
      </div>`;
  }

  /* ---- Courbe d'amortissement */
  _curve(ib, hp) {
    const t = this._t;
    const cv = this._sum.curve || {};
    const gains = (cv.gains || []).map(([m, v]) => [Date.parse(`${m}-15`), v]);
    const proj = (cv.projection || []).map(([d, v]) => [Date.parse(d), v]);
    const steps = (cv.costs || []).map(([d, v]) => [Date.parse(d), v]).sort((a, b) => a[0] - b[0]);
    const pts = [...gains, ...proj, ...steps];
    if (pts.length < 2) return `<div class="block"><div class="bt">${spEsc(t.curve)}${ib("curve")}</div>${hp("curve")}<div class="muted">—</div></div>`;
    const W = 600, H = 200, L = 46, R = 10, T = 10, B = 22;
    let cum = 0;
    const costPts = [];
    steps.forEach(([x, v]) => {
      if (costPts.length) costPts.push([x, cum]);
      cum += v;
      costPts.push([x, cum]);
    });
    const xMax = Math.max(...pts.map((p) => p[0]), Date.now());
    if (costPts.length) costPts.push([xMax, cum]);
    const x0 = Math.min(...pts.map((p) => p[0]));
    const yMax = Math.max(cum, ...pts.map((p) => p[1]), 1) * 1.08;
    const X = (v) => L + ((v - x0) / (xMax - x0 || 1)) * (W - L - R);
    const Y = (v) => T + (1 - v / yMax) * (H - T - B);
    const line = (arr) => arr.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(" ");
    const years = [];
    for (let y = new Date(x0).getFullYear() + 1; y <= new Date(xMax).getFullYear(); y++) years.push(Date.parse(`${y}-01-01`));
    const step = Math.max(1, Math.ceil(years.length / 8));
    const ticks = years.filter((_, i) => i % step === 0).map((ms) => `<line x1="${X(ms)}" x2="${X(ms)}" y1="${T}" y2="${H - B}" class="grid"/><text x="${X(ms)}" y="${H - 6}" class="tick">${new Date(ms).getFullYear()}</text>`).join("");
    const yT = [0, yMax / 2.16, yMax / 1.08].map((v) => `<text x="${L - 4}" y="${Y(v) + 4}" class="ax">${this._money(v)}</text>`).join("");
    return `
      <div class="block">
        <div class="bt">${spEsc(t.curve)}${ib("curve")}</div>${hp("curve")}
        <svg viewBox="0 0 ${W} ${H}" class="chart">
          ${ticks}${yT}
          <polyline points="${line(costPts)}" class="cost"/>
          <polyline points="${line(gains)}" class="gain"/>
          ${proj.length ? `<polyline points="${line(proj)}" class="proj"/>` : ""}
          <line x1="${X(Date.now())}" x2="${X(Date.now())}" y1="${T}" y2="${H - B}" class="now"/>
        </svg>
        <div class="legend"><span><i class="sw g"></i>${spEsc(t.gains)}</span><span><i class="sw c"></i>${spEsc(t.costs)}</span><span><i class="sw p"></i>${spEsc(t.projection)}</span></div>
      </div>`;
  }

  /* ---- Par investissement */
  _invs(ib, hp) {
    const t = this._t;
    const rows = (this._sum.investments || []).map((x) => {
      const kwh = x.kind === "solar" ? x.energy_cost_lifetime : x.kind === "battery" ? x.storage_cost : null;
      return `<div class="inv" data-config="1">
        <div class="iname"><b>${spEsc(x.name)}</b><span class="muted small">${spEsc(t.kinds[x.kind] || x.kind)} · ${this._date(x.start)}</span>${this._est(x.estimated, ib)}</div>
        <div class="igrid">
          <span>${spEsc(t.cost)}<b>${this._money(x.net_cost || 0)}</b></span>
          <span>${spEsc(t.earned)}<b>${this._money(x.savings_total || 0)}</b></span>
          <span>%<b>${x.payback_progress != null ? this._nf(x.payback_progress, 0) : "—"}</b></span>
          <span>${spEsc(t.date)}<b>${x.payback_date ? this._date(x.payback_date, true) : "—"}${x.provisional ? "*" : ""}</b></span>
          <span>${spEsc(t.kwh)}<b>${kwh != null ? this._nf(kwh, 3) : "—"}</b></span>
        </div>
      </div>`;
    });
    return `<div class="block"><div class="bt">${spEsc(t.investments)}${ib("investments")}</div>${hp("investments")}${rows.join("")}</div>`;
  }

  /* ---- Batteries */
  _bats(ib, hp) {
    const t = this._t;
    const list = (this._sum.investments || []).filter((x) => x.kind === "battery");
    if (!list.length) return "";
    const rows = list.map((b) => `<div class="inv">
        <div class="iname"><b>${spEsc(b.name)}</b>${this._est(b.estimated, ib)}</div>
        <div class="igrid">
          <span>${spEsc(t.eff)}<b>${b.round_trip_efficiency != null ? this._nf(b.round_trip_efficiency, 0) + " %" : "—"}</b></span>
          <span>${spEsc(t.cycles)}<b>${b.equivalent_cycles != null ? this._nf(b.equivalent_cycles, 0) : "—"}</b></span>
          <span>${spEsc(t.storage)}<b>${b.storage_cost != null ? this._nf(b.storage_cost, 3) + " €" : "—"}</b></span>
          <span>${spEsc(t.wear)}<b>${b.cycle_wear != null ? this._nf(b.cycle_wear, 3) + " €" : "—"}</b></span>
          <span>${spEsc(t.delivered)}<b>${b.delivered_energy_cost != null ? this._nf(b.delivered_energy_cost, 3) + " €" : "—"}</b></span>
          <span>${spEsc(t.gain)}<b class="${(b.savings_total || 0) < 0 ? "neg" : ""}">${this._money(b.savings_total || 0)}</b></span>
        </div>
        ${b.efficiency_overestimated ? `<div class="muted small">${spEsc(t.eff)} ${spEsc(t.overestimated)}</div>` : ""}
      </div>`);
    return `<div class="block"><div class="bt">${spEsc(t.batteries)}${ib("batteries")}</div>${hp("batteries")}${rows.join("")}</div>`;
  }

  /* ---- Bilan mensuel */
  _monthly(ib, hp) {
    const t = this._t;
    const all = this._sum.monthly || [];
    const months = all.slice(-this._months);
    const invs = (this._sum.investments || []).filter((x) => x.kind !== "extension");
    const W = 600, H = 170, L = 46, B = 22, T = 8;
    const totals = months.map((m) => invs.reduce((s, x) => s + Math.max(0, m[x.id] || 0), 0));
    const negs = months.map((m) => invs.reduce((s, x) => s + Math.min(0, m[x.id] || 0), 0));
    const top = Math.max(1, ...totals), bot = Math.min(0, ...negs);
    const Y = (v) => T + ((top - v) / (top - bot || 1)) * (H - T - B);
    const bw = (W - L - 6) / Math.max(1, months.length);
    let bars = "";
    months.forEach((m, i) => {
      let up = 0, down = 0;
      invs.forEach((x, k) => {
        const v = m[x.id] || 0;
        if (!v) return;
        const a = v > 0 ? up : down, b = a + v;
        if (v > 0) up = b; else down = b;
        const y1 = Y(Math.max(a, b)), y2 = Y(Math.min(a, b));
        bars += `<rect x="${L + i * bw + 2}" y="${y1}" width="${bw - 4}" height="${Math.max(0.5, y2 - y1)}" fill="${COLORS[k % COLORS.length]}"><title>${spEsc(x.name)} · ${spEsc(m.month)} · ${this._money(v, 2)}</title></rect>`;
      });
      if (i % Math.ceil(months.length / 12) === 0) bars += `<text x="${L + i * bw + bw / 2}" y="${H - 6}" class="tick">${spEsc(m.month.slice(5))}/${spEsc(m.month.slice(2, 4))}</text>`;
    });
    const axis = [top, 0].map((v) => `<text x="${L - 4}" y="${Y(v) + 4}" class="ax">${this._money(v)}</text>`).join("");
    return `
      <div class="block">
        <div class="bt">${spEsc(t.monthly)}${ib("monthly")}<span class="grow"></span>
          <button class="chip ${this._months === 12 ? "sel" : ""}" data-months="12">${spEsc(t.months12)}</button>
          <button class="chip ${this._months === 24 ? "sel" : ""}" data-months="24">${spEsc(t.months24)}</button></div>${hp("monthly")}
        <svg viewBox="0 0 ${W} ${H}" class="chart"><line x1="${L}" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" class="grid"/>${axis}${bars}</svg>
        <div class="legend">${invs.map((x, k) => `<span><i class="sw" style="background:${COLORS[k % COLORS.length]}"></i>${spEsc(x.name)}</span>`).join("")}</div>
      </div>`;
  }

  /* ---- Énergie */
  _energy(ib, hp) {
    const t = this._t;
    const a = this._val("self_consumption_rate");
    const b = this._val("self_sufficiency_rate");
    const ring = (v, label) => {
      const p = Math.max(0, Math.min(100, v ?? 0));
      return `<div class="ring"><svg viewBox="0 0 36 36"><circle cx="18" cy="18" r="15.9" class="rbg"/><circle cx="18" cy="18" r="15.9" class="rfg" stroke-dasharray="${p} 100"/></svg>
        <b>${v !== null ? this._nf(v, 0) + " %" : "—"}</b><span>${spEsc(label)}</span></div>`;
    };
    const line = a !== null && b !== null ? t.energyLine.replace("{a}", this._nf(a, 0)).replace("{b}", this._nf(b, 0)) : "";
    return `<div class="block"><div class="bt">${spEsc(t.energy)}${ib("energy")}</div>${hp("energy")}
      <div class="rings">${ring(a, t.selfCons)}${ring(b, t.selfSuff)}</div>
      ${line ? `<div class="muted small">${spEsc(line)}</div>` : ""}</div>`;
  }

  _setOpen(k) {
    this._open = k;
    const root = this.shadowRoot;
    root.querySelectorAll(".help").forEach((h) => h.classList.toggle("show", h.dataset.for === k));
    root.querySelectorAll(".ib").forEach((b) => b.setAttribute("aria-expanded", String(b.dataset.help === k)));
  }

  _wire() {
    const root = this.shadowRoot;
    root.querySelectorAll(".ib").forEach((b) => b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const k = b.dataset.help;
      // une seule bulle ouverte à la fois ; un second appui la ferme
      this._setOpen(this._open === k ? null : k);
    }));
    if (!this._outsideBound) {
      this._outsideBound = true;
      // un appui ailleurs dans la carte ferme la bulle
      root.addEventListener("click", (ev) => {
        if (!this._open || ev.target.closest?.(".ib, .help")) return;
        this._setOpen(null);
      });
    }
    root.querySelectorAll("[data-more]").forEach((el) => el.addEventListener("click", () => {
      const entityId = this._ents.byKey[el.dataset.more];
      if (entityId) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
    }));
    root.querySelectorAll("[data-config]").forEach((el) => el.addEventListener("click", () => {
      history.pushState(null, "", `/config/integrations/integration/${SP_DOMAIN}`);
      window.dispatchEvent(new CustomEvent("location-changed"));
    }));
    root.querySelectorAll("[data-months]").forEach((el) => el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._months = parseInt(el.dataset.months, 10);
      this._sig = null;
      this._render();
    }));
  }
}

class SolarPaybackCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...(config || {}) };
    this._render();
  }
  set hass(hass) {
    this._hass = hass;
    this._render();
  }
  _render() {
    if (!this._hass || !this._config) return;
    const lang = (this._hass.locale?.language || "en").slice(0, 2);
    const t = (SP_I18N[lang] || SP_I18N.en).ed;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.schema = [{ name: "name", selector: { text: {} } }, ...BLOCKS.map((name) => ({ name, selector: { boolean: {} } }))];
      this._form.computeLabel = (s) => t[s.name] || s.name;
      this._form.addEventListener("value-changed", (ev) => {
        const cfg = { ...this._config, ...ev.detail.value };
        for (const k of Object.keys(cfg)) if (cfg[k] === "" || cfg[k] == null || cfg[k] === false) delete cfg[k];
        this._config = cfg;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: cfg }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { ...this._config };
  }
}

const SP_STYLE = `
  :host { display: block; --m: var(--secondary-text-color); --panel: rgba(127,127,127,.12); --line: rgba(127,127,127,.22); --sun: #f5a623; --teal: #26c6a8; }
  ha-card { padding: 16px; display: flex; flex-direction: column; gap: 14px; container-type: inline-size; }
  ha-card.empty { color: var(--m); text-align: center; padding: 24px; }
  ha-icon { --mdc-icon-size: 16px; }
  button { font: inherit; color: inherit; cursor: pointer; }
  .head .title { font-size: 1.15em; font-weight: 700; }
  .prog { position: relative; font-size: .78em; color: var(--m); background: var(--panel); border-radius: 8px; padding: 4px 8px; overflow: hidden; }
  .prog i { position: absolute; left: 0; top: 0; bottom: 0; background: color-mix(in srgb, var(--sun) 25%, transparent); }
  .prog span { position: relative; }
  .block { display: flex; flex-direction: column; gap: 8px; }
  .bt { display: flex; align-items: center; gap: 6px; font-size: .8em; text-transform: uppercase; letter-spacing: .06em; color: var(--m); font-weight: 600; }
  .grow { flex: 1; }
  .big { font-size: 2em; font-weight: 700; display: flex; align-items: baseline; gap: 10px; cursor: pointer; }
  .gauge { height: 10px; border-radius: 5px; background: var(--panel); overflow: hidden; }
  .gauge i { display: block; height: 100%; background: linear-gradient(90deg, var(--sun), var(--teal)); }
  .row { display: flex; justify-content: space-between; gap: 10px; font-size: .9em; }
  .row span { color: var(--m); }
  .tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
  .tiles div { background: var(--panel); border-radius: 10px; padding: 8px; display: flex; flex-direction: column; gap: 2px; text-align: center; }
  .tiles span { font-size: .72em; color: var(--m); }
  .cmp { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: .85em; color: var(--m); }
  .cmp span { display: flex; align-items: center; gap: 5px; }
  .cmp b { color: var(--primary-text-color); }
  .est { font-size: .45em; font-weight: 500; color: var(--m); display: inline-flex; align-items: center; }
  .iname .est { font-size: .75em; }
  .chart { width: 100%; height: auto; display: block; }
  .grid { stroke: var(--line); stroke-width: .6; }
  .tick, .ax { fill: var(--m); font-size: 10px; text-anchor: middle; }
  .ax { text-anchor: end; }
  .gain { fill: none; stroke: var(--teal); stroke-width: 2.4; }
  .cost { fill: none; stroke: var(--m); stroke-width: 1.6; }
  .proj { fill: none; stroke: var(--teal); stroke-width: 2; stroke-dasharray: 5 4; opacity: .8; }
  .now { stroke: var(--primary-text-color); stroke-dasharray: 2 3; opacity: .5; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: .76em; color: var(--m); }
  .legend span { display: flex; align-items: center; gap: 5px; }
  .sw { display: inline-block; width: 12px; height: 8px; border-radius: 2px; }
  .sw.g { background: var(--teal); } .sw.c { background: var(--m); height: 2px; } .sw.p { border-top: 2px dashed var(--teal); height: 0; }
  .inv { background: var(--panel); border-radius: 10px; padding: 8px 10px; display: flex; flex-direction: column; gap: 6px; }
  .inv[data-config] { cursor: pointer; }
  .iname { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .igrid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; font-size: .74em; color: var(--m); }
  .igrid span { display: flex; flex-direction: column; gap: 1px; }
  .igrid b { color: var(--primary-text-color); font-size: 1.15em; font-weight: 600; }
  .neg { color: #ef5350 !important; }
  .muted { color: var(--m); } .small { font-size: .8em; }
  .chip { border: 1px solid var(--line); background: none; border-radius: 999px; padding: 2px 10px; font-size: .9em; text-transform: none; letter-spacing: 0; }
  .chip.sel { background: var(--teal); border-color: var(--teal); color: #fff; }
  .rings { display: flex; gap: 24px; justify-content: center; }
  .ring { position: relative; width: 110px; display: flex; flex-direction: column; align-items: center; gap: 2px; }
  .ring svg { width: 90px; height: 90px; transform: rotate(-90deg); }
  .rbg { fill: none; stroke: var(--panel); stroke-width: 3.2; }
  .rfg { fill: none; stroke: var(--sun); stroke-width: 3.2; stroke-linecap: round; }
  .ring b { position: absolute; top: 33px; font-size: 1.05em; }
  .ring span { font-size: .78em; color: var(--m); }
  .ib { width: 17px; height: 17px; margin-left: 4px; border-radius: 50%; border: 1px solid currentColor; background: none; font-size: 11px;
        line-height: 15px; padding: 0; text-align: center; opacity: .6; font-style: italic; text-transform: none; letter-spacing: 0; font-weight: 600; flex: none; }
  .ib:hover { opacity: 1; }
  .help { display: none; font-size: .82em; line-height: 1.45; color: var(--m); }
  .help.show { display: block; }
  @container (max-width: 460px) {
    .tiles { grid-template-columns: repeat(2, 1fr); }
    .igrid { grid-template-columns: repeat(3, 1fr); }
  }
`;

if (!customElements.get("solar-payback-card")) {
  customElements.define("solar-payback-card", SolarPaybackCard);
  customElements.define("solar-payback-card-editor", SolarPaybackCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "solar-payback-card",
    name: "Rentabilité solaire",
    description: "Gains, amortissement et prix du kWh de l'installation solaire et des batteries",
    preview: true,
    documentationURL: "https://github.com/JVmaisGpeur/ha-rentabilite-solaire",
  });
  console.info(`%c SOLAR-PAYBACK-CARD %c v${SP_VERSION} `, "background:#f5a623;color:#fff", "");
}
