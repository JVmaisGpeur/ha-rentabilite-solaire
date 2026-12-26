"""Critères chiffrés du cahier des charges (exemples fictifs)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from conftest import finance as F
from conftest import gains as G
from conftest import model as M
from conftest import prices as PR

TZ = ZoneInfo("Europe/Paris")
D0 = date(2026, 1, 1)


def inv(**kw):
    base = {"id": "s1", "kind": "solar", "name": "Solaire", "start": "2026-01-01", "cost": 7000, "subsidies": 1000}
    base.update(kw)
    return M.parse_investment(base)


def test_exemple_solaire_660_euros_9_3_ans():
    s = inv()
    assert F.net_cost(s, D0) == 6000
    gain_year = 4000 * 0.75 * 0.22
    assert abs(gain_year - 660) < 1e-9
    pb = F.payback(0, 6000, 660, 365, D0, growth_pct=0, degradation_pct=0.5)
    assert abs(pb.remaining_years - 9.3) < 0.05
    pb3 = F.payback(0, 6000, 660, 365, D0, growth_pct=3, degradation_pct=0.5)
    assert abs(pb3.remaining_years - 8.3) < 0.05
    lcoe = F.energy_cost_lifetime(s, 4000)
    assert abs(lcoe - 0.064) < 0.001


def test_cout_de_stockage_0_22():
    b = M.parse_investment({"id": "b1", "kind": "battery", "name": "Batterie", "start": "2026-01-01", "cost": 2500,
                            "capacity_kwh": 5, "cycles": 6000, "lifetime_years": 10})
    # 250 cycles/an mesurés sur un an
    sc = F.storage_cost(b, date(2027, 1, 1), 0.9, {"b1": 250})
    assert abs(sc - 0.222) < 0.001


def _hour(price, resale, prod=0.0, exp=0.0, imp=0.0, meters=None):
    m = {"sensor.prod": prod}
    m.update(meters or {})
    return G.Hour(datetime(2026, 6, 1, 12, tzinfo=TZ), price, resale, imp, exp, m)


def _bat(**kw):
    d = {"id": "b1", "kind": "battery", "name": "Batterie", "start": "2026-01-01", "cost": 2500, "capacity_kwh": 10,
         "charge_meter": "sensor.c", "discharge_meter": "sensor.d"}
    d.update(kw)
    return M.parse_investment(d)


@pytest.mark.parametrize("resale,solar_part,battery_part", [(0.10, 1.00, 1.25), (0.0, 0.0, 2.25)])
def test_partage_solaire_batterie(resale, solar_part, battery_part):
    s, b = inv(), _bat()
    # 10 kWh de surplus solaire stockés à midi, 9 kWh rendus le soir à 0,25 €
    noon = _hour(0.25, resale, prod=10, meters={"sensor.c": 10})
    evening = G.Hour(datetime(2026, 6, 1, 20, tzinfo=TZ), 0.25, resale, 0, 0, {"sensor.prod": 0, "sensor.d": 9})
    days, _est = G.compute_days([noon, evening], [s, b], "sensor.prod")
    day = days["2026-06-01"]
    assert abs(day["s1"]["gain"] - solar_part) < 1e-9
    assert abs(day["b1"]["gain"] - battery_part) < 1e-9
    assert abs(day[G.TOTAL]["gain"] - (solar_part + battery_part)) < 1e-9


def test_sans_revente_la_charge_solaire_ne_coute_rien():
    b = _bat()
    rows, _ = G.hour_gains(_hour(0.25, 0.0, prod=3, meters={"sensor.c": 3}), [inv(), b], "sensor.prod")
    assert rows["b1"]["gain"] == 0 and rows["b1"]["charge_cost"] == 0


def test_charge_reseau_coute_le_prix_de_l_heure():
    b = _bat()
    rows, _ = G.hour_gains(_hour(0.16, 0.1, prod=0, imp=2, meters={"sensor.c": 2}), [inv(), b], "sensor.prod")
    assert abs(rows["b1"]["gain"] + 0.32) < 1e-9


def test_provenance_mesuree():
    b = _bat(charge_grid_meter="sensor.cg", charge_solar_meter="sensor.cs")
    h = _hour(0.2, 0.1, prod=5, meters={"sensor.c": 4, "sensor.cg": 1.0, "sensor.cs": 3.0})
    rows, est = G.hour_gains(h, [inv(), b], "sensor.prod")
    assert abs(rows["b1"]["charge_solar"] - 3) < 1e-9 and abs(rows["b1"]["charge_grid"] - 1) < 1e-9
    assert "b1" not in est


def test_routeur_sort_de_l_autoconsommation():
    r = M.parse_investment({"id": "r1", "kind": "router", "name": "Routeur", "start": "2026-01-01", "cost": 300,
                            "routed_meter": "sensor.routed"})
    h = _hour(0.25, 0.0, prod=5, exp=1, meters={"sensor.routed": 2})
    h.off_peak_price = 0.16
    rows, _ = G.hour_gains(h, [inv(), r], "sensor.prod")
    assert abs(rows["r1"]["gain"] - 2 * 0.16) < 1e-9
    assert abs(rows["s1"]["self_consumed"] - 2) < 1e-9  # 5 − 1 exporté − 2 routés


def test_batterie_ajoutee_deux_ans_apres():
    s = inv()
    b = _bat(start="2028-01-01")
    h = G.Hour(datetime(2027, 6, 1, 20, tzinfo=TZ), 0.25, 0, 0, 0, {"sensor.prod": 0, "sensor.d": 5})
    rows, _ = G.hour_gains(h, [s, b], "sensor.prod")
    assert "b1" not in rows


def test_extension_moitie_des_gains_et_cout_de_stockage_moyen():
    b = M.parse_investment({"id": "b1", "kind": "battery", "name": "Batterie", "start": "2026-01-01", "cost": 1000,
                            "capacity_kwh": 2.4, "charge_meter": "sensor.c", "discharge_meter": "sensor.d",
                            "extensions": [{"id": "x1", "start": "2027-01-01", "cost": 800, "capacity_kwh": 2.4}]})
    assert b.capacity_at(date(2026, 6, 1)) == 2.4 and b.capacity_at(date(2027, 6, 1)) == 4.8
    h = G.Hour(datetime(2027, 6, 1, 20, tzinfo=TZ), 0.25, 0, 0, 0, {"sensor.d": 4})
    rows, est = G.hour_gains(h, [b], None)
    assert abs(rows["x1"]["gain"] - rows["b1"]["gain"] / 2) < 1e-9 and "x1" in est
    sc = F.storage_cost(b, date(2027, 6, 1), 0.9, {})
    sc_b = 1000 / (2.4 * 6000 * 0.9)
    sc_x = 800 / (2.4 * 6000 * 0.9)
    assert abs(sc - (sc_b + sc_x) / 2) < 1e-9


def test_deux_batteries_compteurs_separes_ou_de_groupe():
    b1 = _bat(id="b1", charge_meter="sensor.c1", discharge_meter="sensor.d1")
    b2 = _bat(id="b2", charge_meter="sensor.c2", discharge_meter="sensor.d2")
    grp = _bat(id="g", charge_meter="sensor.cg", discharge_meter="sensor.dg")
    h = G.Hour(datetime(2026, 6, 1, 20, tzinfo=TZ), 0.25, 0.1, 1, 0,
               {"sensor.d1": 1.5, "sensor.d2": 2.5, "sensor.dg": 4.0, "sensor.c1": 0.5, "sensor.c2": 0.5, "sensor.cg": 1.0})
    sep, _ = G.hour_gains(h, [b1, b2], None)
    one, _ = G.hour_gains(h, [grp], None)
    assert abs(sep[G.TOTAL]["gain"] - one[G.TOTAL]["gain"]) < 1e-9


def test_saut_aberrant_et_remise_a_zero_ignores():
    assert G.clean(-3) is None and G.clean(5000) is None and G.clean(2.5) == 2.5


def test_production_repartie_au_prorata_des_kwc():
    a = inv(id="s1", kwp=3)
    b = inv(id="s2", kwp=6, start="2027-01-01", cost=4000, subsidies=0)
    h = G.Hour(datetime(2027, 6, 1, 12, tzinfo=TZ), 0.25, 0, 0, 0, {"sensor.prod": 9})
    rows, est = G.hour_gains(h, [a, b], "sensor.prod")
    assert abs(rows["s1"]["production"] - 3) < 1e-9 and abs(rows["s2"]["production"] - 6) < 1e-9
    assert {"s1", "s2"} <= est


def test_heure_moitie_hp_moitie_hc():
    grids = PR.parse_grids([{"start": "2026-01-01", "kind": "hphc", "hp": 0.25, "hc": 0.15, "hc_ranges": "23:30-07:30"}])
    p, _r = PR.grid_hour(grids, datetime(2026, 3, 2, 23, tzinfo=TZ))
    assert abs(p - 0.20) < 1e-9


def test_changement_d_offre_date():
    grids = PR.parse_grids([
        {"start": "2025-01-01", "kind": "base", "price": 0.20},
        {"start": "2026-02-01", "kind": "hphc", "hp": 0.27, "hc": 0.16, "hc_ranges": "22:00-06:00", "resale": 0.1},
    ])
    assert PR.grid_hour(grids, datetime(2026, 1, 15, 12, tzinfo=TZ)) == (0.20, None)
    assert PR.grid_hour(grids, datetime(2026, 2, 15, 12, tzinfo=TZ)) == (0.27, 0.1)


def test_prix_avant_le_premier_connu_estime():
    hours = [datetime(2026, 1, 1, h, tzinfo=TZ) for h in range(4)]
    out, est = PR.fill(hours, {hours[2]: 0.2, hours[3]: 0.25})
    assert out[hours[0]] == 0.2 and hours[0] in est and hours[3] not in est


def test_remplacement_sous_garantie_et_hors_garantie():
    s = inv(expenses=[{"when": "2030-01-01", "amount": 250, "under_warranty": True}])
    assert F.net_cost(s, date(2031, 1, 1)) == 6000
    s2 = inv(expenses=[{"when": "2030-01-01", "amount": 250}])
    assert F.net_cost(s2, date(2031, 1, 1)) == 6250
    pb1 = F.payback(0, 6000, 660, 365, D0, 0, 0.5)
    pb2 = F.payback(0, 6250, 660, 365, D0, 0, 0.5)
    assert pb2.when > pb1.when
    # remplacement prévu, désactivé : sorti de la projection
    pb3 = F.payback(0, 6000, 660, 365, D0, 0, 0.5, planned=[])
    assert pb3.when == pb1.when


def test_date_provisoire_sous_12_mois():
    pb = F.payback(100, 6000, 100, 60, D0, 0)
    assert pb.provisional and pb.when is not None


def test_rendement_cote_prise():
    eff, measured = F.efficiency(10, 8.7, 0.9, min_kwh=5)
    assert abs(eff - 0.87) < 1e-9 and measured
    assert F.efficiency(1, 0.9, 0.9) == (0.9, False)


def test_credit_ajoute_les_interets():
    s = inv(loan_amount=6000, loan_rate=3, loan_years=10)
    assert 900 < F.net_cost(s, D0) - 6000 < 1000


def test_report_d_avant_home_assistant():
    s = inv(report_date="2025-12-31", report_kwh=1000, report_self_rate=80)
    assert abs(G.report_gain(s, 0.2, 0.1) - (1000 * (0.8 * 0.2 + 0.2 * 0.1))) < 1e-9
    s2 = inv(report_gains=123.4)
    assert G.report_gain(s2, None, None) == 123.4


def test_batterie_au_dela_de_sa_duree_de_vie():
    b = _bat(capacity_kwh=5, cycles=6000, lifetime_years=10, start="2016-01-01")
    sc_avant = F.storage_cost(b, date(2025, 1, 1), 0.9, {"b1": 2250})
    sc_apres = F.storage_cost(b, date(2030, 1, 1), 0.9, {"b1": 3500})
    assert sc_apres < sc_avant


def test_usure_independante_de_l_usage():
    """v1.0.5 : peu de cycles font monter le coût de stockage, jamais l'usure d'un kWh de plus."""
    b = _bat(capacity_kwh=5, cycles=6000, lifetime_years=10, start="2026-01-01")
    attendu = b.cost / (5 * 6000 * 0.9)
    for jour, faits in ((date(2026, 1, 10), 1), (date(2026, 1, 30), 3), (date(2026, 2, 1), 3), (date(2027, 1, 1), 250)):
        assert abs(F.cycle_wear(b, jour, 0.9, {"b1": faits}) - attendu) < 1e-9
    # le bond du 31e jour : dix fois plus, sans que la batterie ait changé
    assert F.storage_cost(b, date(2026, 2, 1), 0.9, {"b1": 3}) > 10 * F.storage_cost(b, date(2026, 1, 30), 0.9, {"b1": 3})


def test_usure_extensions_frais_et_cas_limites():
    base = {"id": "b1", "kind": "battery", "name": "Batterie", "start": "2026-01-01", "cost": 1000, "capacity_kwh": 2.4,
            "extensions": [{"id": "x1", "start": "2027-01-01", "cost": 800, "capacity_kwh": 2.4}]}
    b = M.parse_investment(base)
    seule, module = 1000 / (2.4 * 6000 * 0.9), 800 / (2.4 * 6000 * 0.9)
    assert abs(F.cycle_wear(b, date(2026, 6, 1), 0.9, {}) - seule) < 1e-9
    assert abs(F.cycle_wear(b, date(2027, 6, 1), 0.9, {}) - (seule + module) / 2) < 1e-9
    # frais annuels : dus avec ou sans cycle ; aides déduites
    frais = M.parse_investment({**base, "extensions": [], "annual_fees": 50, "subsidies": 100})
    assert abs(F.cycle_wear(frais, date(2026, 6, 1), 0.9, {}) - 900 / (2.4 * 6000 * 0.9)) < 1e-9
    # cycles garantis dépassés : répartis sur les cycles vraiment faits
    assert abs(F.cycle_wear(b, date(2026, 6, 1), 0.9, {"b1": 8000}) - 1000 / (2.4 * 8000 * 0.9)) < 1e-9
    # pas encore en service, ou capacité inconnue
    assert F.cycle_wear(b, date(2025, 1, 1), 0.9, {}) is None
    assert F.cycle_wear(M.parse_investment({**base, "capacity_kwh": 0, "extensions": []}), date(2026, 6, 1), 0.9, {}) is None


def test_version_du_code_egale_au_manifeste():
    """v1.0.5 : la fiche des appareils affichait une version vieille de deux publications."""
    import json
    import pathlib
    import re

    dossier = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "solar_payback"
    code = re.search(r'^VERSION = "([^"]+)"', (dossier / "const.py").read_text(encoding="utf-8"), re.M).group(1)
    assert code == json.loads((dossier / "manifest.json").read_text(encoding="utf-8"))["version"]
