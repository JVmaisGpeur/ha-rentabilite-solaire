"""Lecture de Home Assistant : statistiques des compteurs, prix, propositions de l'assistant."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    CHUNK_DAYS,
    ROUTER_DOMAIN,
    ROUTER_ENERGY,
    TARIFF_DOMAIN,
    ZENDURE_CHARGE,
    ZENDURE_CHARGE_GRID,
    ZENDURE_CHARGE_SOLAR,
    ZENDURE_DISCHARGE,
    ZENDURE_DOMAIN,
)

_LOGGER = logging.getLogger(__name__)
ENERGY_FACTORS = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0, "gwh": 1_000_000.0}


def energy_factor(unit: str | None) -> float:
    return ENERGY_FACTORS.get((unit or "kWh").strip().lower(), 1.0)


def state_float(hass: HomeAssistant, entity_id: str | None) -> float | None:
    if not entity_id:
        return None
    st = hass.states.get(entity_id)
    if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(st.state)
    except (TypeError, ValueError):
        return None


def hour_floor(t: datetime) -> datetime:
    return t.replace(minute=0, second=0, microsecond=0)


# ------------------------------------------------------------------ statistiques
async def async_first_statistic(hass: HomeAssistant, ids: list[str]) -> datetime | None:
    """Début de la plus ancienne statistique longue durée parmi ces compteurs."""
    ids = [i for i in ids if i]
    if not ids:
        return None
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    first: datetime | None = None
    start = dt_util.utcnow() - timedelta(days=365 * 30)
    for sid in ids:
        try:
            rows = await get_instance(hass).async_add_executor_job(
                lambda s=sid: statistics_during_period(hass, start, None, {s}, "month", None, {"change"})
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Statistiques de %s illisibles : %s", sid, err)
            continue
        for r in rows.get(sid, [])[:1]:
            ts = _ts(r.get("start"))
            if ts and (first is None or ts < first):
                first = ts
    return first


def _ts(v: Any) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return dt_util.utc_from_timestamp(v)
    if isinstance(v, datetime):
        return v
    return dt_util.parse_datetime(str(v))


async def async_hourly_changes(
    hass: HomeAssistant, ids: list[str], start: datetime, end: datetime
) -> dict[str, dict[datetime, float]]:
    """Variations horaires des compteurs (kWh), {id: {début d'heure UTC: kWh}}.

    Les statistiques longue durée de Home Assistant gèrent déjà les remises à zéro ;
    une variation négative ou aberrante est écartée plus loin (gains.clean).
    """
    ids = sorted({i for i in ids if i})
    if not ids:
        return {}
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period

    rec = get_instance(hass)
    try:
        meta = await rec.async_add_executor_job(lambda: get_metadata(hass, statistic_ids=set(ids)))
        units = {sid: m[1].get("unit_of_measurement") for sid, m in meta.items()}
    except Exception:  # noqa: BLE001
        units = {}
    out: dict[str, dict[datetime, float]] = {sid: {} for sid in ids}
    t = start
    while t < end:
        t2 = min(end, t + timedelta(days=CHUNK_DAYS))
        try:
            stats = await rec.async_add_executor_job(
                lambda a=t, b=t2: statistics_during_period(hass, a, b, set(ids), "hour", None, {"change"})
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Lecture des statistiques impossible : %s", err)
            stats = {}
        for sid, rows in stats.items():
            f = energy_factor(units.get(sid))
            for r in rows:
                ts, ch = _ts(r.get("start")), r.get("change")
                if ts is not None and ch is not None:
                    out[sid][ts] = float(ch) * f
        t = t2
    return out


async def async_hourly_means(
    hass: HomeAssistant, entity_id: str | None, start: datetime, end: datetime
) -> dict[datetime, float]:
    """Moyennes horaires enregistrées d'une entité prix, {début d'heure UTC: €/kWh}."""
    if not entity_id:
        return {}
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    out: dict[datetime, float] = {}
    t = start
    while t < end:
        t2 = min(end, t + timedelta(days=CHUNK_DAYS))
        try:
            stats = await get_instance(hass).async_add_executor_job(
                lambda a=t, b=t2: statistics_during_period(hass, a, b, {entity_id}, "hour", None, {"mean"})
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Historique du prix illisible : %s", err)
            stats = {}
        for r in stats.get(entity_id, []):
            ts, m = _ts(r.get("start")), r.get("mean")
            if ts is not None and m is not None:
                out[ts] = float(m)
        t = t2
    return out


# ------------------------------------------------------------------ Tarifs électricité
async def async_tariff_hours(
    hass: HomeAssistant, entry_id: str | None, start: datetime, end: datetime
) -> tuple[dict[datetime, tuple[float | None, float | None]], dict[str, Any] | None]:
    """Prix passés heure par heure par le service `prix_passes` de Tarifs (≥ 1.2.0).

    Retourne ({début d'heure UTC: (prix, revente)}, dernière modification des grilles).
    """
    if not hass.services.has_service(TARIFF_DOMAIN, "prix_passes"):
        return {}, None
    out: dict[datetime, tuple[float | None, float | None]] = {}
    modif = None
    t = start
    while t < end:
        t2 = min(end, t + timedelta(days=CHUNK_DAYS))
        data: dict[str, Any] = {"debut": dt_util.as_local(t).isoformat(), "fin": dt_util.as_local(t2).isoformat()}
        if entry_id:
            data["config_entry_id"] = entry_id
        try:
            resp = await hass.services.async_call(TARIFF_DOMAIN, "prix_passes", data, blocking=True, return_response=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Service prix_passes de Tarifs indisponible : %s", err)
            return out, modif
        for row in (resp or {}).get("heures") or []:
            ts = dt_util.parse_datetime(row.get("debut") or "")
            if ts is not None:
                out[dt_util.as_utc(ts)] = (row.get("prix"), row.get("prix_revente"))
        modif = (resp or {}).get("derniere_modification") or modif
        t = t2
    return out, modif


def tariff_entries(hass: HomeAssistant) -> list[tuple[str, str]]:
    return [(e.entry_id, e.title) for e in hass.config_entries.async_entries(TARIFF_DOMAIN)]


def tariff_entity(hass: HomeAssistant, entry_id: str | None, key: str) -> str | None:
    if not entry_id:
        return None
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry_id):
        if e.translation_key == key and e.disabled_by is None:
            return e.entity_id
    return None


# ------------------------------------------------------------------ propositions de l'assistant
async def async_energy_meters(hass: HomeAssistant) -> dict[str, list[str]]:
    """Compteurs du tableau Énergie : import, export, solaire, charge, décharge."""
    out: dict[str, list[str]] = {k: [] for k in ("import", "export", "solar", "charge", "discharge")}
    try:
        from homeassistant.components.energy.data import async_get_manager

        prefs = (await async_get_manager(hass)).data or {}
    except Exception:  # noqa: BLE001
        return out
    for s in prefs.get("energy_sources") or []:
        kind = s.get("type")
        if kind == "grid":
            for f in s.get("flow_from") or []:
                if f.get("stat_energy_from"):
                    out["import"].append(f["stat_energy_from"])
            for f in s.get("flow_to") or []:
                if f.get("stat_energy_to"):
                    out["export"].append(f["stat_energy_to"])
            if s.get("stat_energy_from"):
                out["import"].append(s["stat_energy_from"])
            if s.get("stat_energy_to"):
                out["export"].append(s["stat_energy_to"])
        elif kind == "solar" and s.get("stat_energy_from"):
            out["solar"].append(s["stat_energy_from"])
        elif kind == "battery":
            if s.get("stat_energy_from"):
                out["discharge"].append(s["stat_energy_from"])
            if s.get("stat_energy_to"):
                out["charge"].append(s["stat_energy_to"])
    return out


def zendure_meters(hass: HomeAssistant) -> dict[str, list[str]]:
    """Compteurs Zendure proposés pour une batterie (toutes les unités, additionnées).

    Compteurs côté prise de chaque unité ; provenance (v1.7.0) du groupe s'il existe,
    sinon de chaque unité.
    """
    reg = er.async_get(hass)
    by_dev: dict[str, dict[str, str]] = {}
    for e in reg.entities.values():
        if e.platform != ZENDURE_DOMAIN or e.disabled_by is not None:
            continue
        if e.translation_key in (ZENDURE_CHARGE, ZENDURE_DISCHARGE, ZENDURE_CHARGE_GRID, ZENDURE_CHARGE_SOLAR):
            by_dev.setdefault(e.device_id or "", {})[e.translation_key] = e.entity_id
    out: dict[str, list[str]] = {k: [] for k in (ZENDURE_CHARGE, ZENDURE_DISCHARGE, ZENDURE_CHARGE_GRID, ZENDURE_CHARGE_SOLAR)}
    groups = [k for k in by_dev.values() if ZENDURE_CHARGE_GRID in k and ZENDURE_CHARGE not in k]
    for keys in by_dev.values():
        for k in (ZENDURE_CHARGE, ZENDURE_DISCHARGE):
            if k in keys:
                out[k].append(keys[k])
    prov_src = groups[:1] if groups else [k for k in by_dev.values() if ZENDURE_CHARGE in k]
    for keys in prov_src:
        for k in (ZENDURE_CHARGE_GRID, ZENDURE_CHARGE_SOLAR):
            if k in keys:
                out[k].append(keys[k])
    return out

def router_meters(hass: HomeAssistant) -> list[str]:
    reg = er.async_get(hass)
    return [e.entity_id for e in reg.entities.values()
            if e.platform == ROUTER_DOMAIN and e.translation_key == ROUTER_ENERGY and e.disabled_by is None]
