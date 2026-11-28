"""Diagnostics téléchargeables, sans donnée personnelle (noms et entités masqués)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_INVESTMENTS

HIDDEN = "**masqué**"
METER_KEYS = ("solar_meter", "charge_meter", "discharge_meter", "charge_grid_meter", "charge_solar_meter", "routed_meter")


def _inv(d: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in d.items() if k not in ("name", "components", "expenses") + METER_KEYS}
    out["name"] = HIDDEN
    for k in METER_KEYS:
        if d.get(k):
            out[k] = HIDDEN
    out["expenses"] = len(d.get("expenses") or [])
    out["components"] = len(d.get("components") or [])
    return out


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry) -> dict[str, Any]:
    mgr = entry.runtime_data
    cfg = {k: (HIDDEN if k.endswith(("_meter", "_entity", "_entry")) and v else v)
           for k, v in mgr.cfg.items() if k != CONF_INVESTMENTS}
    total = (mgr.data or {}).get("total") or {}
    return {
        "config": cfg,
        "investments": [_inv(d) for d in mgr.cfg.get(CONF_INVESTMENTS) or []],
        "days_stored": len(mgr.days),
        "first_day": min(mgr.days) if mgr.days else None,
        "last_full_day": mgr.last_full_day,
        "estimated_days": len(mgr.estimated),
        "progress": mgr.progress,
        "total": {k: v for k, v in total.items() if not isinstance(v, (list, dict))},
    }
