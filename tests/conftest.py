"""Charge les modules de calcul sans importer Home Assistant (paquet sans __init__)."""

import importlib
import pathlib
import sys
import types

BASE = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "solar_payback"

pkg = types.ModuleType("sp")
pkg.__path__ = [str(BASE)]
sys.modules["sp"] = pkg

model = importlib.import_module("sp.model")
prices = importlib.import_module("sp.prices")
gains = importlib.import_module("sp.gains")
finance = importlib.import_module("sp.finance")
summary = importlib.import_module("sp.summary")
