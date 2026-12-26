"""Capteurs : un appareil par investissement et un appareil « Installation » pour les totaux.

Les clés sont en anglais et stables (contrat d'interface publié dans le README).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_CURRENCY, CONF_DISCOUNT, CONF_PRICE_GROWTH, DOMAIN, VERSION
from .manager import PaybackManager
from .model import BATTERY, SOLAR

TOTAL_ID = "total"
MONEY = "money"
PRICE = "price"


@dataclass(frozen=True, kw_only=True)
class PaybackDescription(SensorEntityDescription):
    kinds: tuple[str, ...] = ()  # types d'investissement ; "installation" pour les totaux
    value: Callable[[dict[str, Any], PaybackManager], Any] | None = None
    unit_kind: str | None = None
    period: str | None = None  # day, month, year : remise à zéro (last_reset)


ALL_INV = ("solar", "battery", "router", "other")
BOTH = ALL_INV + ("installation",)


def _v(key: str):
    return lambda d, m: d.get(key)


def _date(key: str):
    def f(d, m):
        v = d.get(key)
        return date.fromisoformat(v) if v else None

    return f


DESCRIPTIONS: tuple[PaybackDescription, ...] = (
    PaybackDescription(key="savings_total", kinds=BOTH, unit_kind=MONEY, device_class=SensorDeviceClass.MONETARY,
                       state_class=SensorStateClass.TOTAL, suggested_display_precision=2, value=_v("savings_total")),
    PaybackDescription(key="savings_today", kinds=BOTH, unit_kind=MONEY, device_class=SensorDeviceClass.MONETARY,
                       state_class=SensorStateClass.TOTAL, suggested_display_precision=2, value=_v("savings_today"), period="day"),
    PaybackDescription(key="savings_month", kinds=BOTH, unit_kind=MONEY, device_class=SensorDeviceClass.MONETARY,
                       state_class=SensorStateClass.TOTAL, suggested_display_precision=2, value=_v("savings_month"), period="month"),
    PaybackDescription(key="savings_year", kinds=BOTH, unit_kind=MONEY, device_class=SensorDeviceClass.MONETARY,
                       state_class=SensorStateClass.TOTAL, suggested_display_precision=2, value=_v("savings_year"), period="year"),
    PaybackDescription(key="net_cost", kinds=BOTH, unit_kind=MONEY, device_class=SensorDeviceClass.MONETARY,
                       state_class=SensorStateClass.TOTAL, suggested_display_precision=0, value=_v("net_cost")),
    PaybackDescription(key="payback_progress", kinds=BOTH, native_unit_of_measurement=PERCENTAGE,
                       state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=1, value=_v("payback_progress")),
    PaybackDescription(key="payback_date", kinds=BOTH, device_class=SensorDeviceClass.DATE, value=_date("payback_date")),
    PaybackDescription(key="payback_remaining", kinds=BOTH, native_unit_of_measurement=UnitOfTime.YEARS,
                       suggested_display_precision=1, value=_v("payback_remaining")),
    PaybackDescription(key="energy_cost_actual", kinds=(SOLAR,), unit_kind=PRICE, state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=3, value=_v("energy_cost_actual")),
    PaybackDescription(key="energy_cost_lifetime", kinds=(SOLAR,), unit_kind=PRICE, state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=3, value=_v("energy_cost_lifetime")),
    PaybackDescription(key="storage_cost", kinds=(BATTERY,), unit_kind=PRICE, state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=3, value=_v("storage_cost")),
    PaybackDescription(key="cycle_wear", kinds=(BATTERY,), unit_kind=PRICE, state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=3, value=_v("cycle_wear")),
    PaybackDescription(key="delivered_energy_cost", kinds=(BATTERY,), unit_kind=PRICE, state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=3, value=_v("delivered_energy_cost")),
    PaybackDescription(key="round_trip_efficiency", kinds=(BATTERY,), native_unit_of_measurement=PERCENTAGE,
                       state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=1, value=_v("round_trip_efficiency")),
    PaybackDescription(key="equivalent_cycles", kinds=(BATTERY,), state_class=SensorStateClass.TOTAL_INCREASING,
                       suggested_display_precision=0, value=_v("equivalent_cycles")),
    PaybackDescription(key="self_consumption_rate", kinds=("installation",), native_unit_of_measurement=PERCENTAGE,
                       state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=1, value=_v("self_consumption_rate")),
    PaybackDescription(key="self_sufficiency_rate", kinds=("installation",), native_unit_of_measurement=PERCENTAGE,
                       state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=1, value=_v("self_sufficiency_rate")),
    PaybackDescription(key="grid_price_now", kinds=("installation",), unit_kind=PRICE, state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=4, value=lambda d, m: m.grid_price_now()),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    mgr: PaybackManager = entry.runtime_data
    ents: list[PaybackSensor] = []
    for d in DESCRIPTIONS:
        if "installation" in d.kinds:
            ents.append(PaybackSensor(mgr, d, TOTAL_ID, "installation", None))
        for inv in mgr.invs:
            if inv.kind in d.kinds:
                ents.append(PaybackSensor(mgr, d, inv.id, inv.kind, inv.name))
    async_add_entities(ents)


class PaybackSensor(SensorEntity):
    entity_description: PaybackDescription
    _attr_has_entity_name = True
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"summary"})

    def __init__(self, mgr: PaybackManager, d: PaybackDescription, item: str, kind: str, name: str | None) -> None:
        self.mgr = mgr
        self.entity_description = d
        self._item = item
        self._kind = kind
        entry = mgr.entry
        self._attr_translation_key = d.key
        self._attr_unique_id = f"{entry.entry_id}_{item}_{d.key}"
        currency = mgr.cfg.get(CONF_CURRENCY) or "EUR"
        if d.unit_kind == MONEY:
            self._attr_native_unit_of_measurement = currency
        elif d.unit_kind == PRICE:
            self._attr_native_unit_of_measurement = f"{currency}/kWh"
        dev_id = f"{entry.entry_id}_{item}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, dev_id)},
            name=name,
            translation_key="installation" if item == TOTAL_ID else None,
            manufacturer="JVmaisGpeur",
            model=f"Rentabilité solaire · {kind}",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.mgr.add_listener(self.async_write_ha_state))

    @property
    def _data(self) -> dict[str, Any]:
        data = self.mgr.data or {}
        if self._item == TOTAL_ID:
            return data.get("total") or {}
        return (data.get("investments") or {}).get(self._item) or {}

    @property
    def available(self) -> bool:
        return bool(self.mgr.data)

    @property
    def native_value(self) -> Any:
        v = self.entity_description.value(self._data, self.mgr)
        return round(v, 6) if isinstance(v, float) else v

    @property
    def last_reset(self) -> datetime | None:
        p = self.entity_description.period
        if not p:
            return None
        now = dt_util.now()
        d = now.date()
        if p == "month":
            d = d.replace(day=1)
        elif p == "year":
            d = d.replace(month=1, day=1)
        return dt_util.start_of_local_day(d)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        d = self._data
        key = self.entity_description.key
        attrs: dict[str, Any] = {"estimated": bool(d.get("estimated"))}
        if key.startswith("payback"):
            attrs["provisional"] = bool(d.get("provisional"))
            attrs["history_days"] = d.get("history_days")
            attrs["price_growth"] = self.mgr.cfg.get(CONF_PRICE_GROWTH)
            if "beyond_lifetime" in d:
                attrs["beyond_lifetime"] = d.get("beyond_lifetime")
        if key.startswith("savings") or key == "grid_price_now":
            attrs["price_source"] = self.mgr.price_source_label()
        if key == "energy_cost_lifetime":
            attrs.update(expected_kwh_year=d.get("expected_kwh_year"), discount=self.mgr.cfg.get(CONF_DISCOUNT))
        if key == "energy_cost_actual":
            attrs["production_total"] = d.get("production_total")
        if key in ("storage_cost", "cycle_wear"):
            # lisible par un pilote d'énergie pour pondérer plusieurs batteries
            attrs.update(usable_capacity=d.get("capacity_kwh"), equivalent_cycles=d.get("equivalent_cycles"))
        if key == "round_trip_efficiency":
            attrs.update(measured=d.get("efficiency_measured"), overestimated=d.get("efficiency_overestimated"),
                         charged_kwh=d.get("charged_total"), delivered_kwh=d.get("discharged_total"))
        if key == "savings_total" and self._item == TOTAL_ID:
            data = self.mgr.data or {}
            attrs["summary"] = {
                "investments": list((data.get("investments") or {}).values()),
                "monthly": data.get("monthly"),
                "curve": data.get("curve"),
                "currency": self.mgr.cfg.get(CONF_CURRENCY) or "EUR",
                "progress": self.mgr.progress,
                "price_growth": self.mgr.cfg.get(CONF_PRICE_GROWTH),
                "price_source": self.mgr.price_source_label(),
            }
            attrs["recalculating"] = self.mgr.progress is not None
        return attrs
