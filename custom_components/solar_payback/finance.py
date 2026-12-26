"""Amortissement, prix du kWh produit et coût de stockage (module pur).

    coût net   = coût TTC − aides + intérêts + remplacements et dépenses + frais annuels cumulés
    taux       = gains cumulés ÷ coût net
    date       = gains des 12 derniers mois prolongés année par année (hausse des prix,
                 perte de rendement) jusqu'au croisement ; « provisoire » sous 12 mois
    stockage   = coût net de la batterie ÷ kWh qu'elle rendra dans sa vie
                 (capacité × cycles × rendement, cycles = min(garantis, mesurés/an × durée de vie))
    usure      = coût net de la batterie ÷ (capacité × cycles garantis × rendement) : ce que
                 coûte un kWh restitué de plus, quel que soit l'usage fait jusqu'ici
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .model import SOLAR, Investment, _add_years

MAX_YEARS = 60


def years_between(a: date, b: date) -> float:
    return max(0.0, (b - a).days / 365.25)


def net_cost(inv: Investment, at: date, include_extensions: bool = True) -> float:
    """Coût net à date d'un investissement (avec ses extensions déjà ajoutées)."""
    if at < inv.start:
        return 0.0
    cost = inv.cost - inv.subsidies + (inv.loan.interest if inv.loan else 0.0)
    cost += sum(e.cost for e in inv.expenses if not e.planned and e.when <= at)
    cost += inv.annual_fees * years_between(inv.start, at)
    if include_extensions:
        cost += sum(x.cost for x in inv.extensions if x.start <= at)
    return cost


def lifetime_cost(inv: Investment) -> float:
    """Coût sur toute la vie : coût net + frais annuels de toute la durée + remplacements prévus."""
    cost = inv.cost - inv.subsidies + (inv.loan.interest if inv.loan else 0.0)
    cost += inv.annual_fees * inv.lifetime_years
    cost += sum(e.cost for e in inv.expenses if (not e.planned) or e.enabled)
    return cost


@dataclass
class Payback:
    progress: float | None  # %
    when: date | None
    remaining_years: float | None
    provisional: bool
    beyond_lifetime: bool = False


def payback(
    gains_to_date: float,
    cost_to_date: float,
    gains_last_year: float,
    history_days: int,
    today: date,
    growth_pct: float,
    degradation_pct: float = 0.0,
    annual_fees: float = 0.0,
    planned: list[tuple[date, float]] | None = None,
    end_of_life: date | None = None,
) -> Payback:
    """Taux et date d'amortissement estimée.

    `gains_last_year` : gains des 365 derniers jours, ou de l'historique disponible si plus
    court (prolongé à l'année, et la date est « provisoire »).
    """
    progress = gains_to_date / cost_to_date * 100 if cost_to_date > 0 else None
    provisional = history_days < 365
    if history_days <= 0:
        return Payback(progress, None, None, True)
    annual = gains_last_year * 365 / min(history_days, 365)
    if gains_to_date >= cost_to_date:
        return Payback(progress, today, 0.0, provisional)
    if annual <= annual_fees:
        return Payback(progress, None, None, provisional)
    factor = (1 + growth_pct / 100) * (1 - degradation_pct / 100)
    cum, cost = gains_to_date, cost_to_date
    planned = sorted(planned or [])
    for k in range(MAX_YEARS):
        y0 = today + timedelta(days=round(k * 365.25))
        y1 = today + timedelta(days=round((k + 1) * 365.25))
        gain = annual * factor**k
        extra = annual_fees + sum(a for d, a in planned if y0 <= d < y1)
        if cum + gain >= cost + extra:
            need = cost + extra - cum
            frac = need / gain if gain > 0 else 1.0
            years = k + max(0.0, min(1.0, frac))
            when = today + timedelta(days=round(years * 365.25))
            return Payback(progress, when, round(years, 2), provisional, bool(end_of_life and when > end_of_life))
        cum += gain
        cost += extra
    return Payback(progress, None, None, provisional)


def annual_production(inv: Investment, measured_last_year: float | None, history_days: int) -> float | None:
    """Production annuelle attendue : saisie, sinon mesurée (prolongée à l'année), sinon kWc × 1 000."""
    if inv.expected_kwh_year:
        return inv.expected_kwh_year
    if measured_last_year and history_days >= 30:
        return measured_last_year * 365 / min(history_days, 365)
    if inv.kwp:
        return inv.kwp * 1000
    return None


def energy_cost_lifetime(inv: Investment, kwh_year: float | None, discount_pct: float = 0.0) -> float | None:
    """Prix prévu du kWh produit (LCOE ; actualisé si un taux est réglé)."""
    if not kwh_year or inv.kind != SOLAR:
        return None
    d = discount_pct / 100
    years = int(round(inv.lifetime_years))
    capex = inv.cost - inv.subsidies + (inv.loan.interest if inv.loan else 0.0)
    capex += sum(e.cost for e in inv.expenses if (not e.planned) or e.enabled)
    costs = capex + sum(inv.annual_fees / (1 + d) ** k for k in range(years))
    energy = sum(kwh_year * (1 - inv.degradation / 100) ** k / (1 + d) ** k for k in range(years))
    return costs / energy if energy > 0 else None


def energy_cost_actual(inv: Investment, today: date, produced_kwh: float) -> float | None:
    """Prix réel à date : part du coût déjà consommée (au prorata de l'âge) ÷ production mesurée."""
    if inv.kind != SOLAR or produced_kwh <= 0:
        return None
    age = years_between(inv.start, today)
    share = min(1.0, age / inv.lifetime_years) if inv.lifetime_years else 1.0
    return lifetime_cost(inv) * share / produced_kwh


def efficiency(charged: float, discharged: float, default: float, min_kwh: float = 20.0) -> tuple[float, bool]:
    """Rendement mesuré côté prise (rendu ÷ chargé) ; défaut tant que l'historique est court."""
    if charged >= min_kwh and discharged > 0:
        return discharged / charged, True
    return default, False


def storage_cost(
    inv: Investment, today: date, eff: float, cycles_done: dict[str, float], data_since: date | None = None
) -> float | None:
    """Coût de stockage (€ par kWh restitué) : moyenne des modules pondérée par la capacité.

    `cycles_done` : cycles équivalents faits par module (id → cycles) depuis sa mise en service.
    `data_since` : premier jour où les compteurs de la batterie ont bougé ; les cycles par an
    se mesurent sur cette période (au moins 30 jours), sinon les cycles garantis servent.
    Au-delà de la durée de vie, le calcul se fait sur la durée réelle.
    """
    eff = min(max(eff, 0.5), 1.0)
    total_cap = weighted = 0.0
    for mid, start, cost, cap, cycles, life in inv.modules():
        if start > today or cap <= 0:
            continue
        age = years_between(start, today)
        measured = years_between(max(start, data_since or start), today)
        done = cycles_done.get(mid, 0.0)
        if measured >= 30 / 365.25 and done > 0:
            per_year = done / measured
            expected = min(float(cycles), per_year * max(life, age))
        else:
            expected = float(cycles)
        expected = max(expected, done)
        if mid == inv.id:
            cost = lifetime_cost(inv)
        if expected <= 0:
            continue
        sc = cost / (cap * expected * eff)
        weighted += sc * cap
        total_cap += cap
    return weighted / total_cap if total_cap else None


def cycle_wear(inv: Investment, today: date, eff: float, cycles_done: dict[str, float]) -> float | None:
    """Usure d'un kWh restitué de plus (€/kWh) : moyenne des modules pondérée par la capacité.

    Au contraire du coût de stockage, elle ne dépend pas de l'usage : une batterie qui sert peu
    vieillit quand même, et ce coût déjà payé ne doit pas décourager un cycle de plus. Les frais
    annuels, dus avec ou sans cycle, n'y entrent pas.
    """
    eff = min(max(eff, 0.5), 1.0)
    total_cap = weighted = 0.0
    for mid, start, cost, cap, cycles, _life in inv.modules():
        expected = max(float(cycles), cycles_done.get(mid, 0.0))
        if start > today or cap <= 0 or expected <= 0:
            continue
        weighted += max(0.0, cost) / (expected * eff)
        total_cap += cap
    return weighted / total_cap if total_cap else None


def delivered_energy_cost(storage: float | None, charge_cost_eur: float, charged_kwh: float, eff: float) -> float | None:
    """Prix complet du kWh restitué : coût de stockage + coût de l'énergie chargée ÷ rendement."""
    if storage is None or charged_kwh <= 0:
        return storage
    return storage + (charge_cost_eur / charged_kwh) / max(eff, 0.5)


def end_of_life(inv: Investment) -> date:
    return _add_years(inv.start, inv.lifetime_years)
