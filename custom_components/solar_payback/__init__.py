"""Rentabilité solaire : combien l'installation a rapporté, quand elle sera amortie.

Intégration en lecture seule : elle ne pilote rien et n'écrit sur aucun appareil.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.loader import async_get_integration

from .const import (
    CONF_INVESTMENTS,
    DOMAIN,
    PLATFORMS,
    SERVICE_ADD_EXPENSE,
    SERVICE_EXPORT,
    SERVICE_REBUILD,
)
from .manager import PaybackManager, async_clean_up

_LOGGER = logging.getLogger(__name__)
FRONTEND = Path(__file__).parent / "frontend"
CARD = "solar-payback-card.js"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SCHEMA_EXPENSE = vol.Schema(
    {
        vol.Required("investment"): cv.string,
        vol.Required("date"): cv.date,
        vol.Required("amount"): vol.Coerce(float),
        vol.Optional("label", default=""): cv.string,
        vol.Optional("planned", default=False): cv.boolean,
        vol.Optional("under_warranty", default=False): cv.boolean,
    }
)
SCHEMA_REBUILD = vol.Schema({vol.Optional("from_date"): cv.date})


async def async_setup(hass: HomeAssistant, config) -> bool:
    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"/{DOMAIN}/{CARD}", str(FRONTEND / CARD), cache_headers=False)]
    )
    add_extra_js_url(hass, f"/{DOMAIN}/{CARD}?v={integration.version}")
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mgr = PaybackManager(hass, entry)
    entry.runtime_data = mgr
    await mgr.async_setup()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.async_unload()
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await async_clean_up(hass, entry.entry_id)


def _manager(hass: HomeAssistant) -> PaybackManager:
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if getattr(e, "runtime_data", None)]
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return entries[0].runtime_data


def _register_services(hass: HomeAssistant) -> None:
    async def add_expense(call: ServiceCall) -> None:
        mgr = _manager(hass)
        target = call.data["investment"].strip().lower()
        invs = [dict(d) for d in mgr.cfg.get(CONF_INVESTMENTS) or []]
        match = next((d for d in invs if d["id"] == target or str(d.get("name", "")).strip().lower() == target), None)
        if match is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_investment",
                                         translation_placeholders={"name": call.data["investment"]})
        match["expenses"] = list(match.get("expenses") or []) + [{
            "id": uuid.uuid4().hex[:8],
            "when": call.data["date"].isoformat(),
            "amount": call.data["amount"],
            "label": call.data.get("label", ""),
            "planned": call.data.get("planned", False),
            "under_warranty": call.data.get("under_warranty", False),
            "enabled": True,
        }]
        hass.config_entries.async_update_entry(mgr.entry, options={**mgr.entry.options, CONF_INVESTMENTS: invs})

    async def rebuild(call: ServiceCall) -> None:
        mgr = _manager(hass)
        start = call.data.get("from_date")
        hass.async_create_background_task(mgr.async_rebuild(start.isoformat() if start else None), f"{DOMAIN}_rebuild")

    async def export(call: ServiceCall) -> ServiceResponse:
        mgr = _manager(hass)
        path = await hass.async_add_executor_job(mgr.export_csv)
        return {"path": path}

    hass.services.async_register(DOMAIN, SERVICE_ADD_EXPENSE, add_expense, schema=SCHEMA_EXPENSE)
    hass.services.async_register(DOMAIN, SERVICE_REBUILD, rebuild, schema=SCHEMA_REBUILD)
    hass.services.async_register(DOMAIN, SERVICE_EXPORT, export, supports_response=SupportsResponse.OPTIONAL)
