"""Chiffres affichés à partir des agrégats journaliers."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from conftest import gains as G
from conftest import model as M
from conftest import summary as S

TZ = ZoneInfo("Europe/Paris")


def _invs():
    s = M.parse_investment({"id": "s1", "kind": "solar", "name": "Solaire", "start": "2026-01-01", "cost": 7000, "subsidies": 1000})
    b = M.parse_investment({"id": "b1", "kind": "battery", "name": "Batterie", "start": "2028-01-01", "cost": 2500,
                            "capacity_kwh": 5, "charge_meter": "sensor.c", "discharge_meter": "sensor.d"})
    return [s, b]


def _year(start: date, n_days: int, with_battery=False):
    hours = []
    for k in range(n_days):
        d = start + timedelta(days=k)
        # 11 kWh de production à midi, 8,2 autoconsommés, 2,8 exportés ≈ 660 €/an à 0,22
        hours.append(G.Hour(datetime(d.year, d.month, d.day, 12, tzinfo=TZ), 0.22, 0.0, 0, 2.78,
                            {"sensor.prod": 11.0, "sensor.c": 0.0}))
        if with_battery:
            hours.append(G.Hour(datetime(d.year, d.month, d.day, 20, tzinfo=TZ), 0.22, 0.0, 0, 0, {"sensor.d": 2.0}))
    return hours


def test_synthese_solaire_un_an():
    invs = _invs()[:1]
    days, est = G.compute_days(_year(date(2026, 1, 1), 365), invs, "sensor.prod")
    out = S.build(invs, days, date(2026, 12, 31), M.Settings(price_growth=0), est)
    s = out["investments"]["s1"]
    assert abs(s["savings_total"] - 365 * 8.22 * 0.22) < 0.01
    assert not s["provisional"]
    assert s["payback_date"] is not None
    assert 10.9 < s["payback_progress"] < 11.1  # 660 € sur 6 000 €
    assert out["total"]["self_consumption_rate"] > 74
    assert len(out["monthly"]) == 24


def test_batterie_ajoutee_deux_ans_apres_palier():
    invs = _invs()
    hours = _year(date(2026, 1, 1), 365 * 2) + _year(date(2028, 1, 1), 30, with_battery=True)
    days, est = G.compute_days(hours, invs, "sensor.prod")
    out = S.build(invs, days, date(2028, 1, 30), M.Settings(), est)
    b = out["investments"]["b1"]
    assert b["start"] == "2028-01-01" and b["provisional"]
    assert b["savings_total"] > 0
    starts = [c[0] for c in out["curve"]["costs"]]
    assert "2026-01-01" in starts and "2028-01-01" in starts
    s_alone = S.build(invs[:1], days, date(2028, 1, 30), M.Settings(), est)["investments"]["s1"]["savings_total"]
    assert abs(out["investments"]["s1"]["savings_total"] - s_alone) < 1e-6  # le solaire garde ses chiffres


def test_report_affiche_des_la_fin_de_l_assistant():
    s = M.parse_investment({"id": "s1", "kind": "solar", "name": "Solaire", "start": "2020-01-01", "cost": 7000,
                            "report_gains": 3000})
    out = S.build([s], {}, date(2026, 11, 28), M.Settings())
    assert out["investments"]["s1"]["savings_total"] == 3000
    assert out["investments"]["s1"]["estimated"]
    assert 40 < out["investments"]["s1"]["payback_progress"] < 50

def test_compteurs_de_batterie_recents():
    """Batterie en service depuis 2 ans, compteurs repartis de zéro il y a 5 jours :
    l'historique compte 5 jours, pas 2 ans, et le coût de stockage reste sur les cycles garantis."""
    b = M.parse_investment({"id": "b1", "kind": "battery", "name": "Batterie", "start": "2024-12-02", "cost": 4000,
                            "capacity_kwh": 20, "charge_meter": "sensor.c", "discharge_meter": "sensor.d"})
    hours = []
    for k in range(5):
        d = date(2026, 11, 23) + timedelta(days=k)
        hours.append(G.Hour(datetime(d.year, d.month, d.day, 12, tzinfo=TZ), 0.20, 0.0, 0, 0, {"sensor.c": 2.0}))
        hours.append(G.Hour(datetime(d.year, d.month, d.day, 20, tzinfo=TZ), 0.27, 0.0, 0, 0, {"sensor.d": 3.4}))
    # heures à zéro depuis la mise en service (batterie active, compteur sans historique)
    for k in range(0, 700, 7):
        d = date(2024, 12, 2) + timedelta(days=k)
        hours.append(G.Hour(datetime(d.year, d.month, d.day, 12, tzinfo=TZ), 0.2, 0.0, 0, 0, {"sensor.c": 0.0}))
    days, est = G.compute_days(hours, [b], None)
    out = S.build([b], days, date(2026, 11, 27), M.Settings(), est)["investments"]["b1"]
    assert out["history_days"] == 5 and out["provisional"]
    assert abs(out["storage_cost"] - 4000 / (20 * 6000 * out["round_trip_efficiency"] / 100)) < 0.002
    assert out["payback_date"] is not None
    assert abs(out["cycle_wear"] - 4000 / (20 * 6000 * out["round_trip_efficiency"] / 100)) < 0.0002
