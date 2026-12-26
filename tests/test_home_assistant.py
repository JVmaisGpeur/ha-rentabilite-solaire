"""Chargement réel dans Home Assistant : assistant, capteurs, services.

Ignoré si Home Assistant et pytest-homeassistant-custom-component ne sont pas installés
(la CI publique ne lance que les tests des calculs).
"""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402

DOMAIN = "solar_payback"
REPO_COMPONENTS = str(__import__("pathlib").Path(__file__).resolve().parent.parent / "custom_components")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations, hass):
    """L'historique (recorder) doit être prêt avant Home Assistant.

    L'outil de test charge son propre paquet custom_components : on y ajoute le nôtre.
    """
    import custom_components
    from homeassistant import loader

    if REPO_COMPONENTS not in list(custom_components.__path__):
        custom_components.__path__.append(REPO_COMPONENTS)
    hass.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
    yield


async def _run_wizard(hass: HomeAssistant):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "user"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"currency": "eur"})
    assert r["step_id"] == "meters"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {
        "solar_meter": "sensor.production", "import_meter": "sensor.soutirage", "export_meter": "sensor.injection"})
    assert r["step_id"] == "prices"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"price_source": "grid", "resale_price": 0.04})
    assert r["step_id"] == "grid"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {
        "start": "2024-01-01", "kind": "hphc", "hp": 0.27, "hc": 0.20, "hc_ranges": "22:00-06:00"})
    assert r["step_id"] == "solar", r.get("errors")
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {
        "name": "Solaire", "start": "2024-04-01", "cost": 9000, "kwp": 6, "advanced": {"subsidies": 1200}})
    assert r["type"] is FlowResultType.MENU and r["step_id"] == "batteries"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"next_step_id": "battery"})
    assert r["step_id"] == "battery"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {
        "name": "Batterie", "start": "2025-06-01", "cost": 3500, "capacity_kwh": 12,
        "charge_meter": ["sensor.charge"], "discharge_meter": ["sensor.decharge"], "advanced": {}})
    assert r["type"] is FlowResultType.MENU
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"next_step_id": "summary"})
    assert r["step_id"] == "summary"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    return r["result"]


async def test_assistant_et_chargement(recorder_mock, hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = await _run_wizard(hass)
    await hass.async_block_till_done()
    assert entry.data["currency"] == "EUR"
    invs = entry.options["investments"]
    assert [i["kind"] for i in invs] == ["solar", "battery"]
    assert invs[0]["subsidies"] == 1200 and invs[1]["charge_meter"] == ["sensor.charge"]
    states = [s for s in hass.states.async_all("sensor") if s.entity_id.startswith("sensor.")]
    keys = {s.entity_id for s in states}
    assert any("installation" in k for k in keys), keys
    # v1.0.5 : usure par kWh, avec la capacité qui sert à pondérer plusieurs batteries ; version affichée à jour
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.loader import async_get_integration

    usure = [e for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
             if e.translation_key == "cycle_wear"]
    assert len(usure) == 1
    st = hass.states.get(usure[0].entity_id)
    assert st.attributes["unit_of_measurement"] == "EUR/kWh"
    assert "usable_capacity" in st.attributes
    if st.state not in ("unknown", "unavailable"):
        assert 0.04 < float(st.state) < 0.1  # 3 500 € ÷ (12 kWh × 6 000 cycles × rendement)
    version = str((await async_get_integration(hass, DOMAIN)).version)
    appareils = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert appareils and {a.sw_version for a in appareils} == {version}
    assert hass.services.has_service(DOMAIN, "add_expense")
    assert hass.services.has_service(DOMAIN, "rebuild_history")
    assert hass.services.has_service(DOMAIN, "export_report")


async def test_options_ajouter_une_depense(recorder_mock, hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = await _run_wizard(hass)
    await hass.async_block_till_done()
    await hass.services.async_call(DOMAIN, "add_expense", {
        "investment": "Solaire", "date": "2030-01-01", "amount": 250, "label": "Micro-onduleur", "under_warranty": True,
    }, blocking=True)
    await hass.async_block_till_done()
    exp = hass.config_entries.async_get_entry(entry.entry_id).options["investments"][0]["expenses"]
    assert exp[0]["amount"] == 250 and exp[0]["under_warranty"]
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "advanced"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {
        "price_growth": 2, "discount": 0, "default_efficiency": 88, "notify_warranty": False})
    assert r["type"] is FlowResultType.CREATE_ENTRY


async def test_suppression_sans_reste(recorder_mock, hass: HomeAssistant, hass_storage) -> None:
    """v1.0.4 : l'historique calculé et les rappels de garantie partent avec l'intégration."""
    from datetime import timedelta

    from homeassistant.components import persistent_notification
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.solar_payback.manager import _notification_id

    assert await async_setup_component(hass, "http", {})
    entry = await _run_wizard(hass)
    await hass.async_block_till_done()
    mgr = entry.runtime_data
    rappel = _notification_id(entry.entry_id, "test:garantie")
    mgr.notified.append("test:garantie")
    persistent_notification.async_create(hass, "Garantie", notification_id=rappel)
    persistent_notification.async_create(hass, "Autre", notification_id="autre")
    mgr._save()  # écriture en attente au moment de la suppression

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5))
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage
    restantes = persistent_notification._async_get_or_create_notifications(hass)
    assert rappel not in restantes and "autre" in restantes
    assert not er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
