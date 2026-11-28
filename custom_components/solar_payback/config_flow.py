"""Assistant de première installation et menu Configurer.

Assistant : devise → compteurs → prix → solaire → batteries → résumé.
Configurer : ajouter, modifier ou retirer un investissement, une extension de batterie,
une dépense ou un remplacement, une garantie ; compteurs, prix, réglages avancés.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from . import sources as src
from .const import (
    CONF_CURRENCY,
    CONF_DEFAULT_EFFICIENCY,
    CONF_DISCOUNT,
    CONF_EXPORT_METER,
    CONF_GRIDS,
    CONF_IMPORT_METER,
    CONF_INVESTMENTS,
    CONF_NOTIFY_WARRANTY,
    CONF_PRICE_ENTITY,
    CONF_PRICE_GROWTH,
    CONF_PRICE_SOURCE,
    CONF_RESALE_ENTITY,
    CONF_RESALE_PRICE,
    CONF_SOLAR_METER,
    CONF_TARIFF_ENTRY,
    DEFAULTS,
    DOMAIN,
    GRID_KINDS,
    ZENDURE_CHARGE,
    ZENDURE_CHARGE_GRID,
    ZENDURE_CHARGE_SOLAR,
    ZENDURE_DISCHARGE,
)
from .model import BATTERY, DEFAULT_CYCLES, DEFAULT_DEGRADATION, DEFAULT_LIFETIME, KINDS, OTHER, ROUTER, SOLAR

ENERGY = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="energy"))
ENERGY_MULTI = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="energy", multiple=True))
ANY_SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain=["sensor", "input_number"]))
DATE = selector.DateSelector()
TEXT = selector.TextSelector()
BOOL = selector.BooleanSelector()
ADV = "advanced"


def _num(lo: float, hi: float, step: float | str, unit: str | None = None) -> selector.NumberSelector:
    cfg: dict[str, Any] = {"min": lo, "max": hi, "step": step, "mode": selector.NumberSelectorMode.BOX}
    if unit:
        cfg["unit_of_measurement"] = unit
    return selector.NumberSelector(selector.NumberSelectorConfig(**cfg))


def _choice(options: list[str], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options, translation_key=key,
                                                                 mode=selector.SelectSelectorMode.DROPDOWN))


def _opt(key: str, cur: dict, default: Any = None):
    v = cur.get(key, default)
    if v in (None, "", []):
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": v})


def _req(key: str, cur: dict, default: Any = None):
    v = cur.get(key, default)
    return vol.Required(key) if v in (None, "") else vol.Required(key, default=v)


def _clean(d: dict[str, Any]) -> dict[str, Any]:
    """Aplatit la section « Réglages avancés » et retire les champs vides."""
    out = {k: v for k, v in d.items() if k != ADV}
    out.update(d.get(ADV) or {})
    return {k: v for k, v in out.items() if v not in (None, "", [])}


# ------------------------------------------------------------------ formulaires
def meters_schema(cur: dict, suggested: dict[str, list[str]]) -> vol.Schema:
    def first(k):
        return (suggested.get(k) or [None])[0]

    return vol.Schema({
        _req(CONF_SOLAR_METER, cur, first("solar")): ENERGY,
        _req(CONF_IMPORT_METER, cur, first("import")): ENERGY,
        _req(CONF_EXPORT_METER, cur, first("export")): ENERGY,
    })


def prices_schema(cur: dict, has_tariffs: bool) -> vol.Schema:
    sources = (["tarifs"] if has_tariffs else []) + ["entity", "grid"]
    return vol.Schema({
        vol.Required(CONF_PRICE_SOURCE, default=cur.get(CONF_PRICE_SOURCE) or sources[0]): _choice(sources, "price_source"),
        vol.Required(CONF_RESALE_PRICE, default=cur.get(CONF_RESALE_PRICE, 0.0)): _num(0, 2, "any", "€/kWh"),
    })


def tariff_schema(hass, cur: dict) -> vol.Schema:
    entries = src.tariff_entries(hass)
    opts = [selector.SelectOptionDict(value=e, label=t) for e, t in entries]
    return vol.Schema({
        vol.Required(CONF_TARIFF_ENTRY, default=cur.get(CONF_TARIFF_ENTRY) or entries[0][0]):
            selector.SelectSelector(selector.SelectSelectorConfig(options=opts)),
    })


def entity_schema(cur: dict) -> vol.Schema:
    return vol.Schema({_req(CONF_PRICE_ENTITY, cur): ANY_SENSOR, _opt(CONF_RESALE_ENTITY, cur): ANY_SENSOR})


def grid_schema(cur: dict) -> vol.Schema:
    return vol.Schema({
        vol.Required("start", default=cur.get("start") or "2000-01-01"): DATE,
        vol.Required("kind", default=cur.get("kind") or "hphc"): _choice(GRID_KINDS, "grid_kind"),
        _opt("price", cur): _num(0, 5, "any", "€/kWh"),
        _opt("hp", cur): _num(0, 5, "any", "€/kWh"),
        _opt("hc", cur): _num(0, 5, "any", "€/kWh"),
        _opt("hc_ranges", cur, "22:00-06:00"): TEXT,
        _opt("resale", cur): _num(0, 2, "any", "€/kWh"),
    })


def investment_schema(kind: str, cur: dict, suggested: dict[str, list[str]] | None = None) -> vol.Schema:
    suggested = suggested or {}
    fields: dict[Any, Any] = {
        _req("name", cur): TEXT,
        _req("start", cur): DATE,
        _req("cost", cur): _num(0, 1_000_000, 1, "€"),
    }
    adv: dict[Any, Any] = {
        _opt("subsidies", cur): _num(0, 1_000_000, 1, "€"),
        _opt("annual_fees", cur): _num(0, 100_000, 1, "€"),
        vol.Optional("lifetime_years", default=cur.get("lifetime_years") or DEFAULT_LIFETIME.get(kind, 15)): _num(1, 50, 1, "ans"),
    }
    if kind == SOLAR:
        fields[_opt("kwp", cur)] = _num(0, 1000, 0.01, "kWc")
        adv[vol.Optional("degradation", default=cur.get("degradation", DEFAULT_DEGRADATION))] = _num(0, 5, 0.1, "%")
        adv[_opt("expected_kwh_year", cur)] = _num(0, 1_000_000, 1, "kWh")
        adv[_opt("solar_meter", cur)] = ENERGY
    elif kind == BATTERY:
        fields[_req("capacity_kwh", cur)] = _num(0.1, 1000, 0.01, "kWh")
        fields[_req("charge_meter", cur, suggested.get(ZENDURE_CHARGE) or None)] = ENERGY_MULTI
        fields[_req("discharge_meter", cur, suggested.get(ZENDURE_DISCHARGE) or None)] = ENERGY_MULTI
        adv[vol.Optional("cycles", default=cur.get("cycles", DEFAULT_CYCLES))] = _num(100, 50_000, 100)
        adv[_opt("charge_grid_meter", cur, suggested.get(ZENDURE_CHARGE_GRID) or None)] = ENERGY_MULTI
        adv[_opt("charge_solar_meter", cur, suggested.get(ZENDURE_CHARGE_SOLAR) or None)] = ENERGY_MULTI
        adv[vol.Optional("internal_meters", default=cur.get("internal_meters", False))] = BOOL
    elif kind == ROUTER:
        fields[_req("routed_meter", cur, (suggested.get("router") or [None])[0])] = ENERGY
        adv[_opt("ref_price", cur)] = _num(0, 5, "any", "€/kWh")
    adv.update({
        _opt("loan_amount", cur): _num(0, 1_000_000, 1, "€"),
        _opt("loan_rate", cur): _num(0, 30, 0.01, "%"),
        _opt("loan_years", cur): _num(0, 40, 1, "ans"),
        _opt("report_date", cur): DATE,
        _opt("report_kwh", cur): _num(0, 10_000_000, 1, "kWh"),
        _opt("report_self_rate", cur): _num(0, 100, 1, "%"),
        _opt("report_gains", cur): _num(0, 1_000_000, 1, "€"),
    })
    fields[vol.Required(ADV)] = section(vol.Schema(adv), {"collapsed": True})
    return vol.Schema(fields)


def _new_investment(kind: str, data: dict[str, Any], old: dict | None = None) -> dict[str, Any]:
    inv = {"id": (old or {}).get("id") or uuid.uuid4().hex[:8], "kind": kind}
    for k in ("extensions", "expenses", "components"):
        if old and old.get(k):
            inv[k] = old[k]
    inv.update(_clean(data))
    return inv


async def _suggest(hass) -> dict[str, list[str]]:
    out = dict(src.zendure_meters(hass))
    out["router"] = src.router_meters(hass)
    return out


# ------------------------------------------------------------------ assistant
class SolarPaybackConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.options: dict[str, Any] = {CONF_INVESTMENTS: []}

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return SolarPaybackOptionsFlow()

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            self.data[CONF_CURRENCY] = user_input[CONF_CURRENCY].strip().upper() or "EUR"
            return await self.async_step_meters()
        return self.async_show_form(step_id="user", data_schema=vol.Schema(
            {vol.Required(CONF_CURRENCY, default=DEFAULTS[CONF_CURRENCY]): TEXT}))

    async def async_step_meters(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.options.update(user_input)
            return await self.async_step_prices()
        suggested = await src.async_energy_meters(self.hass)
        return self.async_show_form(step_id="meters", data_schema=meters_schema({}, suggested))

    async def async_step_prices(self, user_input=None) -> ConfigFlowResult:
        has_tariffs = bool(src.tariff_entries(self.hass))
        if user_input is not None:
            self.options.update(user_input)
            source = user_input[CONF_PRICE_SOURCE]
            if source == "tarifs":
                if len(src.tariff_entries(self.hass)) == 1:
                    self.options[CONF_TARIFF_ENTRY] = src.tariff_entries(self.hass)[0][0]
                    return await self.async_step_solar()
                return await self.async_step_tariff()
            return await (self.async_step_price_entity() if source == "entity" else self.async_step_grid())
        return self.async_show_form(step_id="prices", data_schema=prices_schema({}, has_tariffs))

    async def async_step_tariff(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.options.update(user_input)
            return await self.async_step_solar()
        return self.async_show_form(step_id="tariff", data_schema=tariff_schema(self.hass, {}))

    async def async_step_price_entity(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.options.update(user_input)
            return await self.async_step_solar()
        return self.async_show_form(step_id="price_entity", data_schema=entity_schema({}))

    async def async_step_grid(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _grid_errors(user_input)
            if not errors:
                self.options[CONF_GRIDS] = [user_input]
                return await self.async_step_solar()
        return self.async_show_form(step_id="grid", data_schema=grid_schema(user_input or {}), errors=errors)

    async def async_step_solar(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.options[CONF_INVESTMENTS].append(_new_investment(SOLAR, user_input))
            return await self.async_step_batteries()
        return self.async_show_form(step_id="solar", data_schema=investment_schema(SOLAR, {"name": "Solaire" if self._fr else "Solar"}))

    async def async_step_batteries(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="batteries", menu_options=["battery", "summary"])

    async def async_step_battery(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.options[CONF_INVESTMENTS].append(_new_investment(BATTERY, user_input))
            return await self.async_step_batteries()
        n = sum(1 for i in self.options[CONF_INVESTMENTS] if i["kind"] == BATTERY) + 1
        name = f"{'Batterie' if self._fr else 'Battery'} {n}"
        return self.async_show_form(step_id="battery", data_schema=investment_schema(BATTERY, {"name": name}, await _suggest(self.hass)))

    async def async_step_summary(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Rentabilité solaire" if self._fr else "Solar payback",
                                           data=self.data, options=self.options)
        invs = self.options[CONF_INVESTMENTS]
        lines = "\n".join(f"- {i.get('name')} : {i.get('cost', 0):,.0f} € ({i.get('start')})" for i in invs)
        return self.async_show_form(step_id="summary", data_schema=vol.Schema({}),
                                    description_placeholders={"investments": lines})

    @property
    def _fr(self) -> bool:
        return (self.hass.config.language or "en").startswith("fr")


def _grid_errors(g: dict[str, Any]) -> dict[str, str]:
    if g.get("kind") == "base" and g.get("price") is None:
        return {"price": "required"}
    if g.get("kind") == "hphc":
        if g.get("hp") is None or g.get("hc") is None:
            return {"base": "hphc_prices"}
        from .prices import parse_ranges

        if not parse_ranges(g.get("hc_ranges")):
            return {"hc_ranges": "ranges"}
    return {}


# ------------------------------------------------------------------ Configurer
class SolarPaybackOptionsFlow(OptionsFlow):
    def __init__(self) -> None:
        self.opts: dict[str, Any] = {}
        self._kind = SOLAR
        self._target: str | None = None

    def _load(self) -> None:
        if not self.opts:
            self.opts = {**self.config_entry.options}
            self.opts[CONF_INVESTMENTS] = [dict(d) for d in self.opts.get(CONF_INVESTMENTS) or []]

    def _invs(self, kinds: tuple[str, ...] = tuple(KINDS)) -> list[dict]:
        return [d for d in self.opts[CONF_INVESTMENTS] if d.get("kind") in kinds]

    def _pick_schema(self, kinds: tuple[str, ...] = tuple(KINDS)) -> vol.Schema:
        opts = [selector.SelectOptionDict(value=d["id"], label=d.get("name", d["id"])) for d in self._invs(kinds)]
        return vol.Schema({vol.Required("investment"): selector.SelectSelector(selector.SelectSelectorConfig(options=opts))})

    def _save(self) -> ConfigFlowResult:
        return self.async_create_entry(title="", data=self.opts)

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        self._load()
        menu = ["add_investment", "edit_investment", "remove_investment", "extension", "expense", "component",
                "meters", "prices", "add_grid", "advanced"]
        if not self._invs():
            menu = [m for m in menu if m not in ("edit_investment", "remove_investment", "expense", "component")]
        if not self._invs((BATTERY,)):
            menu = [m for m in menu if m != "extension"]
        return self.async_show_menu(step_id="init", menu_options=menu)

    # ---- investissements
    async def async_step_add_investment(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._kind = user_input["kind"]
            self._target = None
            return await self.async_step_investment()
        return self.async_show_form(step_id="add_investment", data_schema=vol.Schema(
            {vol.Required("kind", default=BATTERY): _choice(KINDS, "kind")}))

    async def async_step_edit_investment(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._target = user_input["investment"]
            self._kind = next(d for d in self.opts[CONF_INVESTMENTS] if d["id"] == self._target)["kind"]
            return await self.async_step_investment()
        return self.async_show_form(step_id="edit_investment", data_schema=self._pick_schema())

    async def async_step_investment(self, user_input=None) -> ConfigFlowResult:
        old = next((d for d in self.opts[CONF_INVESTMENTS] if d["id"] == self._target), None)
        if user_input is not None:
            inv = _new_investment(self._kind, user_input, old)
            if old:
                self.opts[CONF_INVESTMENTS] = [inv if d["id"] == old["id"] else d for d in self.opts[CONF_INVESTMENTS]]
            else:
                self.opts[CONF_INVESTMENTS].append(inv)
            return self._save()
        cur = dict(old or {})
        if not old:
            cur["name"] = {SOLAR: "Solaire", BATTERY: "Batterie", ROUTER: "Routeur ECS", OTHER: "Autre"}[self._kind]
        return self.async_show_form(step_id="investment", data_schema=investment_schema(self._kind, cur, await _suggest(self.hass)),
                                    description_placeholders={"kind": self._kind})

    async def async_step_remove_investment(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.opts[CONF_INVESTMENTS] = [d for d in self.opts[CONF_INVESTMENTS] if d["id"] != user_input["investment"]]
            return self._save()
        return self.async_show_form(step_id="remove_investment", data_schema=self._pick_schema())

    # ---- extension, dépense, garantie
    async def async_step_extension(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            target = user_input.pop("investment")
            for d in self.opts[CONF_INVESTMENTS]:
                if d["id"] == target:
                    d["extensions"] = list(d.get("extensions") or []) + [{"id": uuid.uuid4().hex[:8], **_clean(user_input)}]
            return self._save()
        schema = self._pick_schema((BATTERY,)).extend({
            vol.Required("start"): DATE,
            vol.Required("cost"): _num(0, 1_000_000, 1, "€"),
            vol.Required("capacity_kwh"): _num(0.1, 1000, 0.01, "kWh"),
            vol.Optional("cycles", default=DEFAULT_CYCLES): _num(100, 50_000, 100),
            vol.Optional("lifetime_years", default=DEFAULT_LIFETIME[BATTERY]): _num(1, 50, 1, "ans"),
            vol.Optional("warranty_end"): DATE,
        })
        return self.async_show_form(step_id="extension", data_schema=schema)

    async def async_step_expense(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            target = user_input.pop("investment")
            for d in self.opts[CONF_INVESTMENTS]:
                if d["id"] == target:
                    d["expenses"] = list(d.get("expenses") or []) + [{"id": uuid.uuid4().hex[:8], **_clean(user_input)}]
            return self._save()
        schema = self._pick_schema().extend({
            vol.Required("when", default=date.today().isoformat()): DATE,
            vol.Required("amount"): _num(0, 1_000_000, 1, "€"),
            vol.Optional("label"): TEXT,
            vol.Optional("planned", default=False): BOOL,
            vol.Optional("enabled", default=True): BOOL,
            vol.Optional("under_warranty", default=False): BOOL,
        })
        return self.async_show_form(step_id="expense", data_schema=schema)

    async def async_step_component(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            target = user_input.pop("investment")
            for d in self.opts[CONF_INVESTMENTS]:
                if d["id"] == target:
                    d["components"] = list(d.get("components") or []) + [_clean(user_input)]
            return self._save()
        schema = self._pick_schema().extend({vol.Required("name"): TEXT, vol.Optional("warranty_end"): DATE})
        return self.async_show_form(step_id="component", data_schema=schema)

    # ---- compteurs, prix, réglages
    async def async_step_meters(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.opts.update(user_input)
            return self._save()
        suggested = await src.async_energy_meters(self.hass)
        return self.async_show_form(step_id="meters", data_schema=meters_schema(self.opts, suggested))

    async def async_step_prices(self, user_input=None) -> ConfigFlowResult:
        has_tariffs = bool(src.tariff_entries(self.hass))
        if user_input is not None:
            self.opts.update(user_input)
            source = user_input[CONF_PRICE_SOURCE]
            if source == "tarifs":
                if len(src.tariff_entries(self.hass)) == 1:
                    self.opts[CONF_TARIFF_ENTRY] = src.tariff_entries(self.hass)[0][0]
                    return self._save()
                return await self.async_step_tariff()
            if source == "entity":
                return await self.async_step_price_entity()
            if not self.opts.get(CONF_GRIDS):
                return await self.async_step_add_grid()
            return self._save()
        return self.async_show_form(step_id="prices", data_schema=prices_schema(self.opts, has_tariffs))

    async def async_step_tariff(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.opts.update(user_input)
            return self._save()
        return self.async_show_form(step_id="tariff", data_schema=tariff_schema(self.hass, self.opts))

    async def async_step_price_entity(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.opts.update(user_input)
            if not user_input.get(CONF_RESALE_ENTITY):
                self.opts.pop(CONF_RESALE_ENTITY, None)
            return self._save()
        return self.async_show_form(step_id="price_entity", data_schema=entity_schema(self.opts))

    async def async_step_add_grid(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _grid_errors(user_input)
            if not errors:
                grids = [g for g in self.opts.get(CONF_GRIDS) or [] if g.get("start") != user_input.get("start")]
                self.opts[CONF_GRIDS] = sorted(grids + [user_input], key=lambda g: str(g.get("start")))
                return self._save()
        return self.async_show_form(step_id="add_grid", data_schema=grid_schema(user_input or {}), errors=errors)

    async def async_step_advanced(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self.opts.update(user_input)
            return self._save()
        o = {**DEFAULTS, **self.opts}
        return self.async_show_form(step_id="advanced", data_schema=vol.Schema({
            vol.Required(CONF_PRICE_GROWTH, default=o[CONF_PRICE_GROWTH]): _num(-10, 20, 0.1, "%"),
            vol.Required(CONF_DISCOUNT, default=o[CONF_DISCOUNT]): _num(0, 20, 0.1, "%"),
            vol.Required(CONF_DEFAULT_EFFICIENCY, default=o[CONF_DEFAULT_EFFICIENCY]): _num(50, 100, 1, "%"),
            vol.Required(CONF_NOTIFY_WARRANTY, default=o[CONF_NOTIFY_WARRANTY]): BOOL,
        }))
