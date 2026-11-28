"""Prix d'achat et de revente heure par heure (module pur, sans Home Assistant).

Trois sources possibles, toutes ramenées à {début d'heure: (prix, revente)} :
- Tarifs électricité : lignes du service `prix_passes` (déjà moyennées par heure) ;
- une entité prix quelconque : ses moyennes horaires enregistrées ;
- une grille saisie ici, datée (Base ou HP/HC avec plages), moyennée par quart d'heure.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

QUARTERS = (0, 15, 30, 45)


def _t(s: str) -> time:
    h, m = s.strip().split(":")
    return time(int(h) % 24, int(m))


def parse_ranges(text: str | None) -> list[tuple[time, time]]:
    """« 22:00-06:00, 12:30-14:30 » → [(22:00, 06:00), (12:30, 14:30)]."""
    out = []
    for part in (text or "").replace(";", ",").split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            try:
                out.append((_t(a), _t(b)))
            except ValueError:
                continue
    return out


def in_ranges(t: time, ranges: list[tuple[time, time]]) -> bool:
    for a, b in ranges:
        if a <= b:
            if a <= t < b:
                return True
        elif t >= a or t < b:  # plage qui passe minuit
            return True
    return False


@dataclass
class Grid:
    """Grille saisie, en vigueur à partir de `start`."""

    start: date
    kind: str = "base"  # base, hphc
    price: float | None = None  # base
    hp: float | None = None
    hc: float | None = None
    hc_ranges: list[tuple[time, time]] | None = None
    resale: float | None = None

    def at(self, t: datetime) -> float | None:
        if self.kind == "hphc":
            return self.hc if in_ranges(t.time(), self.hc_ranges or []) else self.hp
        return self.price


def parse_grids(items: list[dict[str, Any]] | None) -> list[Grid]:
    out = []
    for g in items or []:
        try:
            start = date.fromisoformat(str(g.get("start") or "2000-01-01")[:10])
        except ValueError:
            continue

        def f(k):
            v = g.get(k)
            return None if v in (None, "") else float(v)

        out.append(
            Grid(start, g.get("kind", "base"), f("price"), f("hp"), f("hc"), parse_ranges(g.get("hc_ranges")), f("resale"))
        )
    return sorted(out, key=lambda x: x.start)


def grid_for(grids: list[Grid], day: date) -> Grid | None:
    current = None
    for g in grids:
        if g.start <= day:
            current = g
    return current or (grids[0] if grids else None)


def grid_hour(grids: list[Grid], hour: datetime) -> tuple[float | None, float | None]:
    """(prix moyen de l'heure pondéré par le temps, revente) pour une grille saisie."""
    g = grid_for(grids, hour.date())
    if g is None:
        return None, None
    vals = [g.at(hour + timedelta(minutes=m)) for m in QUARTERS]
    known = [v for v in vals if v is not None]
    return (sum(known) / len(known) if known else None), g.resale


def daily_off_peak(prices: dict[datetime, float]) -> dict[date, float]:
    """Prix le plus bas de chaque jour : prix de référence de l'eau chaude par défaut (HC)."""
    out: dict[date, float] = {}
    for ts, p in prices.items():
        if p is None:
            continue
        d = ts.date()
        out[d] = min(out.get(d, p), p)
    return out


def fill(hours: list[datetime], known: dict[datetime, float | None]) -> tuple[dict[datetime, float], set[datetime]]:
    """Prix de chaque heure ; avant le premier prix connu, le plus ancien disponible (« estimé »).

    Un trou après le premier prix garde le dernier prix connu, lui aussi « estimé ».
    """
    first = next((known[h] for h in sorted(known) if known[h] is not None), None)
    out: dict[datetime, float] = {}
    estimated: set[datetime] = set()
    last = first
    for h in sorted(hours):
        p = known.get(h)
        if p is None:
            if last is None:
                continue
            out[h] = last
            estimated.add(h)
        else:
            out[h] = p
            last = p
    return out, estimated
