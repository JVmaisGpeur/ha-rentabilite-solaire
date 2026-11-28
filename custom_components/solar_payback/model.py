"""Investissements de l'installation (module pur, sans Home Assistant).

Un investissement est un dictionnaire enregistré dans les options de l'entrée ; ce module
le lit en objets typés et donne les valeurs par défaut du cahier des charges.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

SOLAR = "solar"
BATTERY = "battery"
ROUTER = "router"
OTHER = "other"
KINDS = [SOLAR, BATTERY, ROUTER, OTHER]

DEFAULT_LIFETIME = {SOLAR: 25, BATTERY: 10, ROUTER: 15, OTHER: 15}
DEFAULT_DEGRADATION = 0.5  # %/an, solaire
DEFAULT_CYCLES = 6000
DEFAULT_EFFICIENCY = 0.90  # rendement des batteries tant que l'historique est court
DEFAULT_PRICE_GROWTH = 3.0  # %/an
DEFAULT_DISCOUNT = 0.0  # %/an


def _date(v: Any) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


@dataclass
class Expense:
    """Dépense ou remplacement daté ; `planned` : prévu (projection), pas encore fait."""

    when: date
    amount: float
    label: str = ""
    planned: bool = False
    enabled: bool = True  # un remplacement prévu peut être sorti de la projection
    under_warranty: bool = False

    @property
    def cost(self) -> float:
        return 0.0 if self.under_warranty else self.amount


@dataclass
class Component:
    name: str
    warranty_end: date | None = None


@dataclass
class Extension:
    """Module ajouté à une batterie (pack supplémentaire, seconde unité du groupe)."""

    id: str
    start: date
    cost: float
    capacity_kwh: float
    cycles: int = DEFAULT_CYCLES
    lifetime_years: float = DEFAULT_LIFETIME[BATTERY]
    warranty_end: date | None = None


@dataclass
class Loan:
    amount: float
    rate: float  # %/an
    years: float

    @property
    def interest(self) -> float:
        """Intérêts totaux d'un prêt amortissable à mensualités constantes."""
        n = round(self.years * 12)
        if self.amount <= 0 or n <= 0:
            return 0.0
        r = self.rate / 100 / 12
        if r <= 0:
            return 0.0
        monthly = self.amount * r / (1 - (1 + r) ** -n)
        return monthly * n - self.amount


@dataclass
class Investment:
    id: str
    kind: str
    name: str
    start: date
    cost: float
    subsidies: float = 0.0
    annual_fees: float = 0.0
    lifetime_years: float = 0.0
    # solaire
    kwp: float | None = None
    degradation: float = DEFAULT_DEGRADATION
    expected_kwh_year: float | None = None
    solar_meter: Any = None  # compteur propre (ou liste) ; sinon le compteur commun, au prorata des kWc
    # batterie
    capacity_kwh: float | None = None
    cycles: int = DEFAULT_CYCLES
    # un compteur, ou une liste (batteries d'un groupe) : leurs variations s'additionnent
    charge_meter: Any = None
    discharge_meter: Any = None
    charge_grid_meter: Any = None
    charge_solar_meter: Any = None
    internal_meters: bool = False  # compteurs côté cellules : rendement surestimé
    extensions: list[Extension] = field(default_factory=list)
    # routeur
    routed_meter: Any = None
    ref_price: float | None = None  # prix de référence de l'eau chaude ; HC du jour sinon
    # communs
    loan: Loan | None = None
    expenses: list[Expense] = field(default_factory=list)
    components: list[Component] = field(default_factory=list)
    # report d'avant Home Assistant
    report_date: date | None = None
    report_kwh: float | None = None
    report_self_rate: float | None = None  # %
    report_gains: float | None = None

    def __post_init__(self) -> None:
        if not self.lifetime_years:
            self.lifetime_years = DEFAULT_LIFETIME.get(self.kind, 15)

    @property
    def end(self) -> date:
        """Fin de vie annoncée."""
        return _add_years(self.start, self.lifetime_years)

    def meters(self) -> list[str]:
        out: list[str] = []
        for m in (self.solar_meter, self.charge_meter, self.discharge_meter, self.charge_grid_meter,
                  self.charge_solar_meter, self.routed_meter):
            if m:
                out += list(m) if isinstance(m, (list, tuple)) else [m]
        return out

    def capacity_at(self, day: date) -> float:
        """Capacité utile en service ce jour-là (batterie de base + extensions déjà ajoutées)."""
        cap = self.capacity_kwh or 0.0
        return cap + sum(x.capacity_kwh for x in self.extensions if x.start <= day)

    def modules(self) -> list[tuple[str, date, float, float, int, float]]:
        """(id, début, coût, capacité, cycles, durée de vie) : la batterie et ses extensions."""
        out = [(self.id, self.start, self.cost - self.subsidies, self.capacity_kwh or 0.0, self.cycles, self.lifetime_years)]
        out += [(x.id, x.start, x.cost, x.capacity_kwh, x.cycles, x.lifetime_years) for x in self.extensions]
        return out


def _add_years(d: date, years: float) -> date:
    whole = int(years)
    try:
        base = d.replace(year=d.year + whole)
    except ValueError:  # 29 février
        base = d.replace(year=d.year + whole, day=28)
    from datetime import timedelta

    return base + timedelta(days=round((years - whole) * 365.25))


def parse_investment(d: dict[str, Any]) -> Investment:
    kind = d.get("kind", OTHER)
    loan = None
    if _f(d.get("loan_amount")) > 0:
        loan = Loan(_f(d.get("loan_amount")), _f(d.get("loan_rate")), _f(d.get("loan_years")))
    return Investment(
        id=str(d["id"]),
        kind=kind,
        name=d.get("name") or kind,
        start=_date(d.get("start")) or date.today(),
        cost=_f(d.get("cost")),
        subsidies=_f(d.get("subsidies")),
        annual_fees=_f(d.get("annual_fees")),
        lifetime_years=_f(d.get("lifetime_years")),
        kwp=_f(d.get("kwp")) or None,
        degradation=_f(d.get("degradation"), DEFAULT_DEGRADATION),
        expected_kwh_year=_f(d.get("expected_kwh_year")) or None,
        solar_meter=d.get("solar_meter") or None,
        capacity_kwh=_f(d.get("capacity_kwh")) or None,
        cycles=int(_f(d.get("cycles"), DEFAULT_CYCLES)) or DEFAULT_CYCLES,
        charge_meter=d.get("charge_meter") or None,
        discharge_meter=d.get("discharge_meter") or None,
        charge_grid_meter=d.get("charge_grid_meter") or None,
        charge_solar_meter=d.get("charge_solar_meter") or None,
        internal_meters=bool(d.get("internal_meters", False)),
        extensions=[
            Extension(
                id=str(x.get("id")),
                start=_date(x.get("start")) or date.today(),
                cost=_f(x.get("cost")),
                capacity_kwh=_f(x.get("capacity_kwh")),
                cycles=int(_f(x.get("cycles"), DEFAULT_CYCLES)) or DEFAULT_CYCLES,
                lifetime_years=_f(x.get("lifetime_years"), DEFAULT_LIFETIME[BATTERY]) or DEFAULT_LIFETIME[BATTERY],
                warranty_end=_date(x.get("warranty_end")),
            )
            for x in d.get("extensions") or []
        ],
        routed_meter=d.get("routed_meter") or None,
        ref_price=_f(d.get("ref_price")) or None,
        loan=loan,
        expenses=[
            Expense(
                when=_date(x.get("when")) or date.today(),
                amount=_f(x.get("amount")),
                label=x.get("label", ""),
                planned=bool(x.get("planned", False)),
                enabled=bool(x.get("enabled", True)),
                under_warranty=bool(x.get("under_warranty", False)),
            )
            for x in d.get("expenses") or []
        ],
        components=[Component(x.get("name", ""), _date(x.get("warranty_end"))) for x in d.get("components") or []],
        report_date=_date(d.get("report_date")),
        report_kwh=_f(d.get("report_kwh")) or None,
        report_self_rate=_f(d.get("report_self_rate")) or None,
        report_gains=_f(d.get("report_gains")) or None,
    )


@dataclass
class Settings:
    price_growth: float = DEFAULT_PRICE_GROWTH  # %/an
    discount: float = DEFAULT_DISCOUNT  # %/an (LCOE actualisé)
    default_efficiency: float = DEFAULT_EFFICIENCY
