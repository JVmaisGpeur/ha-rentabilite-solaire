"""Chiffres affichés, à partir des agrégats journaliers (module pur).

Entrée : {jour ISO: {clé: {champ: valeur}}} (voir gains.py). Sortie : un dictionnaire par
investissement (et par extension), le total de l'installation, le bilan mensuel et la
courbe d'amortissement de la carte.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from . import finance as F
from .gains import TOTAL, report_gain
from .model import BATTERY, SOLAR, Investment, Settings

Days = dict[str, dict[str, dict[str, float]]]


def _sum(days: Days, key: str, field: str, start: date | None = None, end: date | None = None) -> float:
    s = 0.0
    for dk, rows in days.items():
        if (start and dk < start.isoformat()) or (end and dk > end.isoformat()):
            continue
        row = rows.get(key)
        if row:
            s += row.get(field, 0.0)
    return s


ACTIVITY = ("production", "charge", "discharge", "routed", "exported", "imported")


def _first_day(days: Days, key: str) -> date | None:
    """Premier jour où les compteurs de cet investissement ont vraiment bougé.

    Une ligne à zéro (batterie en service mais compteur pas encore enregistré, ou
    remis à zéro) ne compte pas : sinon l'historique paraîtrait plus long qu'il n'est.
    """
    ks = sorted(
        dk for dk, rows in days.items()
        if key in rows and any(abs(rows[key].get(f, 0.0)) > 1e-6 for f in ACTIVITY)
    )
    return date.fromisoformat(ks[0]) if ks else None


def _periods(days: Days, key: str, today: date) -> dict[str, float]:
    return {
        "savings_total": _sum(days, key, "gain"),
        "savings_today": _sum(days, key, "gain", today, today),
        "savings_month": _sum(days, key, "gain", today.replace(day=1), today),
        "savings_year": _sum(days, key, "gain", today.replace(month=1, day=1), today),
    }


def _round(d: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for k, v in d.items():
        out[k] = round(v, 4) if isinstance(v, float) else v
    return out


def investment_summary(
    inv: Investment, days: Days, today: date, s: Settings, estimated: set[str],
    oldest_price: float | None = None, oldest_resale: float | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {"id": inv.id, "kind": inv.kind, "name": inv.name, "start": inv.start.isoformat()}
    out.update(_periods(days, inv.id, today))
    rep = report_gain(inv, oldest_price, oldest_resale)
    if rep:
        out["savings_total"] += rep
        out["report_gains"] = rep
        estimated = estimated | {inv.id}
    first = _first_day(days, inv.id)
    history_days = max(0, (today - max(first, inv.start)).days + 1) if first else 0
    year_ago = today - timedelta(days=364)
    last_year = _sum(days, inv.id, "gain", year_ago, today)
    cost = F.net_cost(inv, today)
    planned = [(e.when, e.cost) for e in inv.expenses if e.planned and e.enabled and e.when > today]
    planned += [(x.start, x.cost) for x in inv.extensions if x.start > today]
    pb = F.payback(
        out["savings_total"], cost, last_year, history_days, today, s.price_growth,
        inv.degradation if inv.kind == SOLAR else 0.0, inv.annual_fees, planned, F.end_of_life(inv),
    )
    out.update(
        net_cost=cost,
        payback_progress=pb.progress,
        payback_date=pb.when.isoformat() if pb.when else None,
        payback_remaining=pb.remaining_years,
        provisional=pb.provisional,
        beyond_lifetime=pb.beyond_lifetime,
        end_of_life=F.end_of_life(inv).isoformat(),
        estimated=inv.id in estimated,
        history_days=history_days,
        last_year_savings=last_year,
    )
    if inv.kind == SOLAR:
        produced = _sum(days, inv.id, "production") + (inv.report_kwh or 0.0)
        kwh_year = F.annual_production(inv, _sum(days, inv.id, "production", year_ago, today), history_days)
        out.update(
            production_total=produced,
            expected_kwh_year=kwh_year,
            energy_cost_actual=F.energy_cost_actual(inv, today, produced),
            energy_cost_lifetime=F.energy_cost_lifetime(inv, kwh_year, s.discount),
        )
    if inv.kind == BATTERY:
        charged = _sum(days, inv.id, "charge")
        discharged = _sum(days, inv.id, "discharge")
        eff, measured = F.efficiency(charged, discharged, s.default_efficiency)
        cycles = {inv.id: _sum(days, inv.id, "cycles")}
        for x in inv.extensions:
            cycles[x.id] = _sum(days, inv.id, "cycles", x.start)
        sc = F.storage_cost(inv, today, eff, cycles, first)
        c_kwh = _sum(days, inv.id, "charge", year_ago, today)
        c_eur = _sum(days, inv.id, "charge_cost", year_ago, today)
        out.update(
            charged_total=charged,
            discharged_total=discharged,
            round_trip_efficiency=eff * 100,
            efficiency_measured=measured,
            efficiency_overestimated=inv.internal_meters,
            equivalent_cycles=cycles[inv.id],
            capacity_kwh=inv.capacity_at(today),
            storage_cost=sc,
            cycle_wear=F.cycle_wear(inv, today, eff, cycles),
            delivered_energy_cost=F.delivered_energy_cost(sc, c_eur, c_kwh, eff),
            charge_grid_total=_sum(days, inv.id, "charge_grid"),
            charge_solar_total=_sum(days, inv.id, "charge_solar"),
        )
    if inv.kind == "router":
        out["routed_total"] = _sum(days, inv.id, "routed")
    return _round(out)


def extension_summary(bat: Investment, x, days: Days, today: date, s: Settings) -> dict[str, Any]:
    out: dict[str, Any] = {"id": x.id, "kind": "extension", "parent": bat.id, "name": f"{bat.name} +{x.capacity_kwh:g} kWh",
                           "start": x.start.isoformat()}
    out.update(_periods(days, x.id, today))
    history_days = max(0, (today - x.start).days + 1)
    last_year = _sum(days, x.id, "gain", today - timedelta(days=364), today)
    cost = x.cost if x.start <= today else 0.0
    pb = F.payback(out["savings_total"], cost, last_year, history_days, today, s.price_growth)
    out.update(net_cost=cost, payback_progress=pb.progress, payback_date=pb.when.isoformat() if pb.when else None,
               payback_remaining=pb.remaining_years, provisional=pb.provisional, estimated=True,
               capacity_kwh=x.capacity_kwh)
    return _round(out)


def build(
    invs: list[Investment], days: Days, today: date, s: Settings,
    estimated_by_day: dict[str, set[str]] | None = None,
    oldest_price: float | None = None, oldest_resale: float | None = None,
) -> dict[str, Any]:
    est: set[str] = set()
    for keys in (estimated_by_day or {}).values():
        est |= set(keys)
    items = [investment_summary(i, days, today, s, est, oldest_price, oldest_resale) for i in invs]
    exts = [extension_summary(i, x, days, today, s) for i in invs for x in i.extensions]
    total = _total(invs, items, days, today, s)
    return {
        "today": today.isoformat(),
        "investments": {x["id"]: x for x in items + exts},
        "total": total,
        "monthly": monthly(days, [i.id for i in invs], today),
        "curve": curve(invs, items, days, today, s, total),
    }


def _total(invs: list[Investment], items: list[dict], days: Days, today: date, s: Settings) -> dict[str, Any]:
    out: dict[str, Any] = {k: sum(x[k] for x in items) for k in ("savings_total", "savings_today", "savings_month", "savings_year", "net_cost")}
    last_year = sum(x["last_year_savings"] for x in items)
    first = min((date.fromisoformat(x["start"]) for x in items), default=today)
    first_data = min((_first_day(days, i.id) or today for i in invs), default=today)
    history_days = max(0, (today - max(first, first_data)).days + 1)
    # perte de rendement du total : celle du solaire, au prorata de sa part des gains
    solar_share = sum(x["last_year_savings"] for x in items if x["kind"] == SOLAR) / last_year if last_year > 0 else 0.0
    deg = sum(i.degradation for i in invs if i.kind == SOLAR) / max(1, sum(1 for i in invs if i.kind == SOLAR))
    fees = sum(i.annual_fees for i in invs)
    planned = [(e.when, e.cost) for i in invs for e in i.expenses if e.planned and e.enabled and e.when > today]
    planned += [(x.start, x.cost) for i in invs for x in i.extensions if x.start > today]
    planned += [(i.start, F.net_cost(i, i.start)) for i in invs if i.start > today]
    pb = F.payback(out["savings_total"], out["net_cost"], last_year, history_days, today, s.price_growth,
                   deg * solar_share, fees, planned)
    year_ago = today - timedelta(days=364)
    prod = _sum(days, TOTAL, "production", year_ago, today)
    exp = _sum(days, TOTAL, "exported", year_ago, today)
    imp = _sum(days, TOTAL, "imported", year_ago, today)
    cons = _sum(days, TOTAL, "consumption", year_ago, today)
    out.update(
        payback_progress=pb.progress,
        payback_date=pb.when.isoformat() if pb.when else None,
        payback_remaining=pb.remaining_years,
        provisional=pb.provisional,
        history_days=history_days,
        last_year_savings=last_year,
        self_consumption_rate=(prod - exp) / prod * 100 if prod > 0 else None,
        self_sufficiency_rate=(1 - imp / cons) * 100 if cons > 0 else None,
        production_year=prod,
        consumption_year=cons,
        estimated=any(x.get("estimated") for x in items),
    )
    return _round(out)


def monthly(days: Days, keys: list[str], today: date, months: int = 24) -> list[dict[str, Any]]:
    """Gains par mois et par investissement, les `months` derniers mois."""
    by: dict[str, dict[str, float]] = {}
    for dk, rows in days.items():
        m = dk[:7]
        for k in keys:
            if k in rows:
                by.setdefault(m, {})[k] = by.setdefault(m, {}).get(k, 0.0) + rows[k].get("gain", 0.0)
    out = []
    y, mo = today.year, today.month
    for _ in range(months):
        m = f"{y:04d}-{mo:02d}"
        out.append({"month": m, **{k: round(v, 2) for k, v in by.get(m, {}).items()}})
        mo -= 1
        if mo == 0:
            y, mo = y - 1, 12
    return list(reversed(out))


def curve(invs: list[Investment], items: list[dict], days: Days, today: date, s: Settings, total: dict) -> dict[str, Any]:
    """Gains cumulés par mois, paliers de coût à chaque investissement, projection annuelle."""
    cum, points = 0.0, []
    report = sum(x.get("report_gains") or 0.0 for x in items)
    months = sorted({dk[:7] for dk in days})
    by_month: dict[str, float] = {}
    for dk, rows in days.items():
        by_month[dk[:7]] = by_month.get(dk[:7], 0.0) + rows.get(TOTAL, {}).get("gain", 0.0)
    cum = report
    for m in months:
        cum += by_month.get(m, 0.0)
        points.append([m, round(cum, 2)])
    steps = sorted(
        [[i.start.isoformat(), round(F.net_cost(i, i.start, include_extensions=False), 2), i.name] for i in invs]
        + [[x.start.isoformat(), round(x.cost, 2), i.name] for i in invs for x in i.extensions]
        + [[e.when.isoformat(), round(e.cost, 2), e.label or i.name] for i in invs for e in i.expenses if e.cost and (not e.planned or e.enabled)]
    )
    projection = []
    annual = total.get("last_year_savings") or 0.0
    hd = total.get("history_days") or 0
    if hd > 0 and annual > 0:
        annual = annual * 365 / min(hd, 365)
        c = total["savings_total"]
        horizon = total.get("payback_remaining") or 25
        for k in range(int(min(max(horizon, 1), 40)) + 2):
            projection.append([(today + timedelta(days=round(k * 365.25))).isoformat(), round(c, 2)])
            c += annual * (1 + s.price_growth / 100) ** k
    return {"gains": points, "costs": steps, "projection": projection}
