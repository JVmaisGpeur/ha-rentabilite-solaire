"""Partage des gains de chaque heure entre les investissements (module pur).

Chaque kWh est valorisé au prix qu'il aurait coûté au moment où il a été utilisé ; le
solaire, chaque batterie et chaque routeur reçoivent leur part, sans double comptage :

    G_solaire  = E_auto · P_achat + E_inj · P_revente + (E_bat,sol + E_routée) · P_revente
    G_batterie = E_rendue · P_achat − E_charge,réseau · P_achat − E_charge,sol · P_revente
    G_routeur  = E_routée · (P_réf,ECS − P_revente)
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from .model import BATTERY, ROUTER, SOLAR, Investment

MAX_KWH_PER_HOUR = 100.0  # au-delà, saut aberrant d'un compteur : l'heure est ignorée pour lui
TOTAL = "_total"
COMMON_SOLAR = "_solar"  # compteur de production commun (onduleur central, passerelle)

FIELDS = (
    "gain", "production", "self_consumed", "exported", "charge", "discharge",
    "charge_grid", "charge_solar", "charge_cost", "routed", "cycles",
)


@dataclass
class Hour:
    """Variations des compteurs sur une heure (kWh) et prix de l'heure."""

    start: datetime
    price: float  # €/kWh d'achat, pondéré par le temps
    resale: float = 0.0
    imported: float = 0.0
    exported: float = 0.0
    meters: dict[str, float] = field(default_factory=dict)  # entity_id → kWh de l'heure
    off_peak_price: float | None = None  # prix HC du jour (référence de l'eau chaude)
    price_estimated: bool = False


def clean(v: float | None) -> float | None:
    """Une variation négative (remise à zéro) ou aberrante n'est pas comptée."""
    if v is None or v < 0 or v > MAX_KWH_PER_HOUR:
        return None
    return v


def _active(invs: list[Investment], day: date) -> list[Investment]:
    return [i for i in invs if i.start <= day]


def hour_gains(h: Hour, invs: list[Investment], common_solar: str | None) -> tuple[dict[str, dict[str, float]], set[str]]:
    """Gains et énergies de l'heure par investissement (et extension), plus le total.

    Retourne ({clé: {champ: valeur}}, clés dont un chiffre est estimé).
    """
    day = h.start.date()
    active = _active(invs, day)
    out: dict[str, dict[str, float]] = defaultdict(lambda: dict.fromkeys(FIELDS, 0.0))
    estimated: set[str] = set()
    p, r = h.price, h.resale or 0.0

    def meter(eid) -> float | None:
        """Un compteur, ou la somme de plusieurs (batteries d'un groupe) ; None si l'un manque."""
        if not eid:
            return None
        ids = eid if isinstance(eid, (list, tuple)) else [eid]
        vals = [clean(h.meters.get(i)) for i in ids]
        if any(v is None for v in vals):
            return None
        return sum(vals)

    # ---- production solaire, compteur propre ou commun au prorata des kWc
    solars = [i for i in active if i.kind == SOLAR]
    prod: dict[str, float] = {}
    shared = [i for i in solars if not i.solar_meter]
    for i in solars:
        if i.solar_meter:
            prod[i.id] = meter(i.solar_meter) or 0.0
    common = meter(common_solar)
    if shared and common:
        weights = [i.kwp or 0.0 for i in shared]
        if not any(weights):
            weights = [1.0] * len(shared)
        total_w = sum(weights)
        for i, w in zip(shared, weights):
            prod[i.id] = common * w / total_w
            if len(shared) > 1:
                estimated.add(i.id)  # production répartie au prorata des kWc
    production = sum(prod.values())
    exported = clean(h.exported) or 0.0
    imported = clean(h.imported) or 0.0

    # ---- batteries : part solaire de la charge, mesurée (Zendure 1.7.0) ou estimée
    surplus = max(0.0, production - exported)
    total_charge = total_discharge = total_charge_sol = 0.0
    for b in (i for i in active if i.kind == BATTERY):
        c = meter(b.charge_meter) or 0.0
        d = meter(b.discharge_meter) or 0.0
        cg, cs = meter(b.charge_grid_meter), meter(b.charge_solar_meter)
        if cg is not None and cs is not None and (cg + cs) > 0:
            # provenance mesurée : ramenée à l'énergie côté prise
            c_sol = c * cs / (cg + cs)
        else:
            c_sol = min(c, surplus)  # estimée : solaire tant que la production de l'heure le permet
            if c > 0:
                estimated.add(b.id)
        surplus = max(0.0, surplus - c_sol)
        c_grid = max(0.0, c - c_sol)
        gain = d * p - c_grid * p - c_sol * r
        cap = b.capacity_at(day)
        row = out[b.id]
        row["gain"] += gain
        row["charge"] += c
        row["discharge"] += d
        row["charge_grid"] += c_grid
        row["charge_solar"] += c_sol
        row["charge_cost"] += c_grid * p + c_sol * r
        row["cycles"] += d / cap if cap else 0.0
        # extensions : leur part du gain au prorata de la capacité en service
        for x in b.extensions:
            if x.start <= day and cap:
                share = x.capacity_kwh / cap
                xr = out[x.id]
                xr["gain"] += gain * share
                xr["discharge"] += d * share
                xr["charge"] += c * share
                estimated.add(x.id)
        total_charge += c
        total_discharge += d
        total_charge_sol += c_sol

    # ---- routeurs
    total_routed = 0.0
    for rt in (i for i in active if i.kind == ROUTER):
        e = meter(rt.routed_meter) or 0.0
        ref = rt.ref_price if rt.ref_price is not None else (h.off_peak_price if h.off_peak_price is not None else p)
        out[rt.id]["gain"] += e * (ref - r)
        out[rt.id]["routed"] += e
        total_routed += e

    # ---- solaire
    self_direct = max(0.0, production - exported - total_charge_sol - total_routed)
    solar_gain = self_direct * p + exported * r + (total_charge_sol + total_routed) * r
    for i in solars:
        share = prod.get(i.id, 0.0) / production if production > 0 else (1.0 / len(solars))
        row = out[i.id]
        row["gain"] += solar_gain * share
        row["production"] += prod.get(i.id, 0.0)
        row["self_consumed"] += self_direct * share
        row["exported"] += exported * share

    t = out[TOTAL]
    t["production"] += production
    t["exported"] += exported
    t["imported"] = t.get("imported", 0.0) + imported
    t["consumption"] = t.get("consumption", 0.0) + max(0.0, imported + production - exported - total_charge + total_discharge)
    t["self_consumed"] += self_direct
    t["charge"] += total_charge
    t["discharge"] += total_discharge
    t["routed"] += total_routed
    t["gain"] += sum(v["gain"] for k, v in out.items() if k != TOTAL and not _is_extension(k, invs))
    if h.price_estimated:
        estimated.update(k for k in out)
    return dict(out), estimated


def _is_extension(key: str, invs: list[Investment]) -> bool:
    return any(x.id == key for i in invs for x in i.extensions)


def add_into(days: dict[str, dict[str, dict[str, float]]], day: date, rows: dict[str, dict[str, float]]) -> None:
    """Ajoute les chiffres d'une heure à l'agrégat de son jour."""
    dk = day.isoformat()
    agg = days.setdefault(dk, {})
    for key, row in rows.items():
        a = agg.setdefault(key, {})
        for f, v in row.items():
            a[f] = a.get(f, 0.0) + v


def compute_days(
    hours: list[Hour], invs: list[Investment], common_solar: str | None
) -> tuple[dict[str, dict[str, dict[str, float]]], dict[str, set[str]]]:
    """Agrégats journaliers {jour: {clé: {champ: valeur}}} et clés estimées par jour."""
    days: dict[str, dict[str, dict[str, float]]] = {}
    est: dict[str, set[str]] = defaultdict(set)
    for h in hours:
        rows, e = hour_gains(h, invs, common_solar)
        add_into(days, h.start.date(), rows)
        if e:
            est[h.start.date().isoformat()].update(e)
    return days, dict(est)


def report_gain(inv: Investment, price: float | None, resale: float | None) -> float | None:
    """Gains d'avant Home Assistant : saisis, ou production × taux d'autoconsommation × prix."""
    if inv.report_gains is not None:
        return inv.report_gains
    if inv.report_kwh and price is not None:
        rate = (inv.report_self_rate if inv.report_self_rate is not None else 70.0) / 100
        return inv.report_kwh * (rate * price + (1 - rate) * (resale or 0.0))
    return None
