"""Traductions : mêmes clés en français et en anglais, toutes les entités et étapes traduites."""

import json
import pathlib
import re

BASE = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "solar_payback"


def _keys(d, prefix=""):
    out = set()
    for k, v in d.items():
        p = f"{prefix}.{k}" if prefix else k
        out |= _keys(v, p) if isinstance(v, dict) else {p}
    return out


def _load(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def test_memes_cles_fr_en():
    assert _keys(_load("translations/fr.json")) == _keys(_load("translations/en.json")) == _keys(_load("strings.json"))


def test_capteurs_traduits():
    keys = set(re.findall(r'\(key="(\w+)"', (BASE / "sensor.py").read_text(encoding="utf-8")))
    fr = _load("translations/fr.json")["entity"]["sensor"]
    assert keys and keys <= set(fr)


def test_etapes_traduites():
    flow = (BASE / "config_flow.py").read_text(encoding="utf-8")
    steps = set(re.findall(r'step_id="(\w+)"', flow))
    fr = _load("translations/fr.json")
    known = set(fr["config"]["step"]) | set(fr["options"]["step"])
    assert steps <= known, steps - known


def test_services_traduits():
    svc = (BASE / "services.yaml").read_text(encoding="utf-8")
    names = set(re.findall(r"^(\w+):", svc, re.M))
    assert names <= set(_load("translations/fr.json")["services"])