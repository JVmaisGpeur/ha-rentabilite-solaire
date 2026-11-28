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