"""Constantes de la Rentabilité solaire."""

from __future__ import annotations

DOMAIN = "solar_payback"
VERSION = "1.0.1"
PLATFORMS = ["sensor"]
STORE_VERSION = 1

# Intégrations de l'écosystème, lues si elles sont là (jamais obligatoires)
TARIFF_DOMAIN = "tarifs_electricite"
ZENDURE_DOMAIN = "zendure_local"
ROUTER_DOMAIN = "f1atb_routeur"

# ------------------------------------------------------------------ configuration
CONF_CURRENCY = "currency"
CONF_SOLAR_METER = "solar_meter"
CONF_IMPORT_METER = "import_meter"
CONF_EXPORT_METER = "export_meter"
CONF_PRICE_SOURCE = "price_source"  # tarifs, entity, grid
CONF_TARIFF_ENTRY = "tariff_entry"
CONF_PRICE_ENTITY = "price_entity"
CONF_RESALE_ENTITY = "resale_entity"
CONF_RESALE_PRICE = "resale_price"
CONF_GRIDS = "grids"
CONF_INVESTMENTS = "investments"
CONF_PRICE_GROWTH = "price_growth"
CONF_DISCOUNT = "discount"
CONF_DEFAULT_EFFICIENCY = "default_efficiency"
CONF_NOTIFY_WARRANTY = "notify_warranty"

PRICE_SOURCES = ["tarifs", "entity", "grid"]
GRID_KINDS = ["base", "hphc"]

DEFAULTS = {
    CONF_CURRENCY: "EUR",
    CONF_RESALE_PRICE: 0.0,
    CONF_PRICE_GROWTH: 3.0,
    CONF_DISCOUNT: 0.0,
    CONF_DEFAULT_EFFICIENCY: 90,
    CONF_NOTIFY_WARRANTY: True,
}

# ------------------------------------------------------------------ fonctionnement
CHUNK_DAYS = 31  # lecture des statistiques et des prix par tranches
WARRANTY_NOTICE_DAYS = 90
SERVICE_ADD_EXPENSE = "add_expense"
SERVICE_REBUILD = "rebuild_history"
SERVICE_EXPORT = "export_report"
SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"

# Clés Zendure proposées pour une batterie (compteurs côté prise, provenance v1.7.0)
ZENDURE_CHARGE = "energy_grid_input"
ZENDURE_DISCHARGE = "energy_output_home"
ZENDURE_INTERNAL = ("energy_charged", "energy_discharged")
ZENDURE_CHARGE_GRID = "energy_charged_grid"
ZENDURE_CHARGE_SOLAR = "energy_charged_solar"
ROUTER_ENERGY = "routed_energy_total"