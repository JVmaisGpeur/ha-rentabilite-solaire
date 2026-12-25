"""Gestionnaire : reconstruction du passé, calcul horaire, persistance des agrégats."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import sources as src
from .const import (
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
    STORE_VERSION,
    WARRANTY_NOTICE_DAYS,
)
from .gains import Hour, compute_days
from .model import Investment, Settings, parse_investment
from .prices import daily_off_peak, fill, grid_hour, parse_grids
from .summary import build

_LOGGER = logging.getLogger(__name__)
REBUILD_CHUNK_DAYS = 60


def _store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}")


def _notification_id(entry_id: str, key: str) -> str:
    return f"{DOMAIN}_{entry_id}_{key}"


async def async_clean_up(hass: HomeAssistant, entry_id: str) -> None:
    """Intégration supprimée : son historique calculé et ses rappels de garantie partent aussi (v1.0.4)."""
    from homeassistant.components import persistent_notification

    store = _store(hass, entry_id)
    for key in (await store.async_load() or {}).get("notified", []):
        persistent_notification.async_dismiss(hass, _notification_id(entry_id, key))
    await store.async_remove()


class PaybackManager:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.cfg: dict[str, Any] = {**DEFAULTS, **entry.data, **entry.options}
        self.invs: list[Investment] = [parse_investment(d) for d in self.cfg.get(CONF_INVESTMENTS) or []]
        self.settings = Settings(
            price_growth=float(self.cfg[CONF_PRICE_GROWTH]),
            discount=float(self.cfg[CONF_DISCOUNT]),
            default_efficiency=float(self.cfg[CONF_DEFAULT_EFFICIENCY]) / 100,
        )
        self.grids = parse_grids(self.cfg.get(CONF_GRIDS))
        self._store: Store = _store(hass, entry.entry_id)
        self.days: dict[str, dict[str, dict[str, float]]] = {}
        self.estimated: dict[str, set[str]] = {}
        self.last_full_day: str | None = None
        self.tariff_modified: str | None = None
        self.oldest_price: float | None = None
        self.oldest_resale: float | None = None
        self.notified: list[str] = []
        self.data: dict[str, Any] = {}
        self.progress: float | None = None  # % pendant une reconstruction
        self.price_estimated_days: int = 0
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None

    # ------------------------------------------------------------ abonnés
    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb) if cb in self._listeners else None

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    # ------------------------------------------------------------ cycle de vie
    def signature(self) -> str:
        """Empreinte de ce qui change les gains passés (compteurs, prix, investissements)."""
        keys = (CONF_SOLAR_METER, CONF_IMPORT_METER, CONF_EXPORT_METER, CONF_PRICE_SOURCE, CONF_TARIFF_ENTRY,
                CONF_PRICE_ENTITY, CONF_RESALE_ENTITY, CONF_RESALE_PRICE, CONF_GRIDS)
        calc = {k: self.cfg.get(k) for k in keys}
        calc["inv"] = [
            {k: d.get(k) for k in ("id", "kind", "start", "kwp", "solar_meter", "capacity_kwh", "charge_meter",
                                   "discharge_meter", "charge_grid_meter", "charge_solar_meter", "routed_meter",
                                   "ref_price", "extensions")}
            for d in self.cfg.get(CONF_INVESTMENTS) or []
        ]
        return hashlib.sha256(json.dumps(calc, sort_keys=True, default=str).encode()).hexdigest()[:16]

    async def async_setup(self) -> None:
        data = await self._store.async_load() or {}
        same = data.get("signature") == self.signature()
        if same:
            self.days = data.get("days") or {}
            self.estimated = {k: set(v) for k, v in (data.get("estimated") or {}).items()}
            self.last_full_day = data.get("last_full_day")
        self.tariff_modified = data.get("tariff_modified")
        self.oldest_price = data.get("oldest_price")
        self.oldest_resale = data.get("oldest_resale")
        self.notified = list(data.get("notified") or [])
        self._refresh_summary()
        self._unsubs.append(async_track_time_change(self.hass, self._hourly, minute=12, second=0))
        self._unsubs.append(async_track_time_change(self.hass, self._daily, hour=9, minute=0, second=0))
        start = None if not same or not self.days else self.last_full_day
        self._task = self.hass.async_create_background_task(self.async_rebuild(start), f"{DOMAIN}_rebuild")

    async def async_unload(self) -> None:
        for u in self._unsubs:
            u()
        if self._task and not self._task.done():
            self._task.cancel()
        await self._save_now()

    def _dump(self) -> dict[str, Any]:
        return {
            "signature": self.signature(),
            "days": {d: {k: {f: round(v, 5) for f, v in row.items()} for k, row in rows.items()} for d, rows in self.days.items()},
            "estimated": {k: sorted(v) for k, v in self.estimated.items()},
            "last_full_day": self.last_full_day,
            "tariff_modified": self.tariff_modified,
            "oldest_price": self.oldest_price,
            "oldest_resale": self.oldest_resale,
            "notified": self.notified,
        }

    def _save(self) -> None:
        self._store.async_delay_save(self._dump, 30)

    async def _save_now(self) -> None:
        await self._store.async_save(self._dump())

    # ------------------------------------------------------------ calcul
    def meter_ids(self) -> list[str]:
        ids = [self.cfg.get(CONF_SOLAR_METER), self.cfg.get(CONF_IMPORT_METER), self.cfg.get(CONF_EXPORT_METER)]
        for i in self.invs:
            ids += i.meters()
        return sorted({i for i in ids if i})

    async def async_rebuild(self, from_day: str | None = None) -> None:
        """Recalcule les agrégats journaliers depuis `from_day` (None : depuis le début)."""
        async with self._lock:
            try:
                await self._rebuild(from_day)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Calcul de la rentabilité impossible")
            finally:
                self.progress = None
                self._refresh_summary()

    async def _rebuild(self, from_day: str | None) -> None:
        if not self.invs:
            return
        now = dt_util.now()
        end = src.hour_floor(now)
        if from_day:
            start_day = date.fromisoformat(from_day)
        else:
            first_inv = min(i.start for i in self.invs)
            first_stat = await src.async_first_statistic(self.hass, self.meter_ids())
            start_day = max(first_inv, dt_util.as_local(first_stat).date()) if first_stat else first_inv
        start = dt_util.start_of_local_day(start_day)
        if start >= end:
            return
        total = (end - start).total_seconds()
        t = start
        new_days: dict[str, dict[str, dict[str, float]]] = {}
        new_est: dict[str, set[str]] = {}
        while t < end:
            t2 = min(end, dt_util.start_of_local_day((t + timedelta(days=REBUILD_CHUNK_DAYS)).date()))
            if from_day is None or (end - start) > timedelta(days=3):
                self.progress = round((t - start).total_seconds() / total * 100, 1)
                self._notify()
            days, est = await self._compute(t, t2)
            new_days.update(days)
            for k, v in est.items():
                new_est.setdefault(k, set()).update(v)
            t = t2
        cut = start_day.isoformat()
        self.days = {d: v for d, v in self.days.items() if d < cut} | new_days
        self.estimated = {d: v for d, v in self.estimated.items() if d < cut} | new_est
        self.last_full_day = (now.date() - timedelta(days=1)).isoformat()
        self._save()

    async def _prices(self, start: datetime, end: datetime) -> tuple[dict[datetime, float | None], dict[datetime, float | None]]:
        """Prix d'achat et de revente de chaque heure (UTC)."""
        source = self.cfg.get(CONF_PRICE_SOURCE)
        price: dict[datetime, float | None] = {}
        resale: dict[datetime, float | None] = {}
        hours = _hours(start, end)
        if source == "tarifs":
            rows, modif = await src.async_tariff_hours(self.hass, self.cfg.get(CONF_TARIFF_ENTRY), start, end)
            for h in hours:
                p, r = rows.get(h, (None, None))
                price[h], resale[h] = p, r
            if modif:
                self._check_modification(modif)
        elif source == "entity":
            means = await src.async_hourly_means(self.hass, self.cfg.get(CONF_PRICE_ENTITY), start, end)
            r_means = await src.async_hourly_means(self.hass, self.cfg.get(CONF_RESALE_ENTITY), start, end) if self.cfg.get(CONF_RESALE_ENTITY) else {}
            for h in hours:
                price[h] = means.get(h)
                resale[h] = r_means.get(h)
        else:
            for h in hours:
                p, r = grid_hour(self.grids, dt_util.as_local(h))
                price[h], resale[h] = p, r
        fixed = float(self.cfg.get(CONF_RESALE_PRICE) or 0.0)
        for h in hours:
            if resale.get(h) is None:
                resale[h] = fixed
        return price, resale

    async def _compute(self, start: datetime, end: datetime):
        ids = self.meter_ids()
        changes = await src.async_hourly_changes(self.hass, ids, start, end)
        price_raw, resale = await self._prices(start, end)
        hours = _hours(start, end)
        known = {h: p for h, p in price_raw.items() if p is not None}
        if known and self.oldest_price is None:
            first = min(known)
            self.oldest_price, self.oldest_resale = known[first], resale.get(first)
        if not known and self.oldest_price is not None:
            known = {hours[0]: self.oldest_price}
        prices, estimated = fill(hours, {**price_raw, **known})
        local = {h: dt_util.as_local(h) for h in hours}
        off_peak = daily_off_peak({local[h]: p for h, p in prices.items()})
        common = self.cfg.get(CONF_SOLAR_METER)
        hour_objs = []
        for h in hours:
            if h not in prices:
                continue
            meters = {sid: series[h] for sid, series in changes.items() if h in series}
            if not meters:
                continue
            hour_objs.append(Hour(
                start=local[h],
                price=prices[h],
                resale=resale.get(h) or 0.0,
                imported=meters.get(self.cfg.get(CONF_IMPORT_METER) or "", 0.0),
                exported=meters.get(self.cfg.get(CONF_EXPORT_METER) or "", 0.0),
                meters=meters,
                off_peak_price=off_peak.get(local[h].date()),
                price_estimated=h in estimated,
            ))
        return await self.hass.async_add_executor_job(compute_days, hour_objs, self.invs, common)

    def _check_modification(self, modif: dict[str, Any]) -> None:
        """Tarifs signale une correction de grille : recalcul depuis sa date d'effet."""
        quand = modif.get("quand")
        if not quand or quand == self.tariff_modified:
            return
        first_seen = self.tariff_modified is None and not self.days
        self.tariff_modified = quand
        self._save()
        if first_seen:
            return
        depuis = modif.get("depuis")
        _LOGGER.info("Prix corrigés dans Tarifs (effet %s) : recalcul de la période touchée", depuis or "dès l'origine")
        self.hass.async_create_background_task(self.async_rebuild(depuis), f"{DOMAIN}_tariff_fix")

    async def _hourly(self, _now=None) -> None:
        if self._lock.locked():
            return
        yesterday = (dt_util.now().date() - timedelta(days=1)).isoformat()
        start = min(self.last_full_day or yesterday, yesterday)
        await self.async_rebuild(start)

    async def _daily(self, _now=None) -> None:
        if not self.cfg.get(CONF_NOTIFY_WARRANTY, True):
            return
        today = dt_util.now().date()
        for i in self.invs:
            items = [(c.name, c.warranty_end) for c in i.components] + [(f"{i.name} +{x.capacity_kwh:g} kWh", x.warranty_end) for x in i.extensions]
            for name, end in items:
                if not end:
                    continue
                key = f"{i.id}:{name}:{end.isoformat()}"
                if key in self.notified or not (today <= end <= today + timedelta(days=WARRANTY_NOTICE_DAYS)):
                    continue
                self.notified.append(key)
                from homeassistant.components import persistent_notification

                persistent_notification.async_create(
                    self.hass,
                    _warranty_text(self.hass, i.name, name, end),
                    title=_warranty_title(self.hass),
                    notification_id=_notification_id(self.entry.entry_id, key),
                )
        self._save()

    # ------------------------------------------------------------ synthèse
    def _refresh_summary(self) -> None:
        today = dt_util.now().date()
        try:
            self.data = build(self.invs, self.days, today, self.settings, self.estimated, self.oldest_price, self.oldest_resale)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Synthèse de la rentabilité impossible")
            self.data = {}
        self.price_estimated_days = len(self.estimated)
        self._notify()

    def grid_price_now(self) -> float | None:
        source = self.cfg.get(CONF_PRICE_SOURCE)
        if source == "tarifs":
            return src.state_float(self.hass, src.tariff_entity(self.hass, self.cfg.get(CONF_TARIFF_ENTRY), "prix_actuel"))
        if source == "entity":
            return src.state_float(self.hass, self.cfg.get(CONF_PRICE_ENTITY))
        p, _r = grid_hour(self.grids, src.hour_floor(dt_util.now()))
        return None if p is None else round(p, 5)

    def price_source_label(self) -> str:
        return self.cfg.get(CONF_PRICE_SOURCE) or "grid"

    # ------------------------------------------------------------ services
    def export_csv(self) -> str:
        """Récapitulatif mensuel (gains par investissement) dans le dossier de configuration."""
        path = self.hass.config.path(f"{DOMAIN}_report.csv")
        names = {i.id: i.name for i in self.invs}
        months: dict[str, dict[str, float]] = {}
        for dk, rows in self.days.items():
            m = months.setdefault(dk[:7], {})
            for k, row in rows.items():
                if k in names:
                    m[k] = m.get(k, 0.0) + row.get("gain", 0.0)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["month", *names.values(), "total"])
            for m in sorted(months):
                vals = [round(months[m].get(k, 0.0), 2) for k in names]
                w.writerow([m, *vals, round(sum(vals), 2)])
        return path


def _hours(start: datetime, end: datetime) -> list[datetime]:
    t = dt_util.as_utc(start).replace(minute=0, second=0, microsecond=0)
    e = dt_util.as_utc(end)
    out = []
    while t < e:
        out.append(t)
        t += timedelta(hours=1)
    return out


def _fr(hass: HomeAssistant) -> bool:
    return (hass.config.language or "en").startswith("fr")


def _warranty_title(hass: HomeAssistant) -> str:
    return "Rentabilité solaire : fin de garantie" if _fr(hass) else "Solar payback: warranty ending"


def _warranty_text(hass: HomeAssistant, inv: str, comp: str, end: date) -> str:
    if _fr(hass):
        return f"La garantie de « {comp} » ({inv}) se termine le {end.strftime('%d/%m/%Y')}."
    return f"The warranty of \"{comp}\" ({inv}) ends on {end.isoformat()}."
