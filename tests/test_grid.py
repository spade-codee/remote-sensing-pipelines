import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def grid(tmp_path, monkeypatch):
    monkeypatch.setenv("GEO_DATA", str(tmp_path / "data"))
    spec = importlib.util.spec_from_file_location("grid_detect", ROOT / "02-grid" / "02_detect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def night(i, lagos, accra, **extra):
    cities = {"Lagos": {"sum": lagos, "role": "target"}, "Accra": {"sum": accra, "role": "control"}}
    return {"date": f"2024-01-{i:02d}", "utc": "00:30", "cities": {**cities, **extra}}


def test_moonlight_divides_out_but_a_collapse_does_not(grid):
    moon = [1.0, 1.9, 1.2, 1.7, 1.1, 2.0, 1.4, 1.6, 1.3, 1.8, 1.0, 1.5]
    rows = [night(i + 1, 100 * m * (1 + 0.01 * (i % 3)), 50 * m) for i, m in enumerate(moon)]
    rows.append(night(13, 30 * 1.9, 50 * 1.9))
    events = grid.anomalies(grid.series(rows, ["Lagos"], ["Accra"], []))
    assert [e["date"] for e in events] == ["2024-01-13"]
    assert events[0]["drop_pct"] < -60


def test_nights_missing_a_city_are_left_out(grid):
    rows = [night(1, 100, 50), night(2, 100, 50)]
    del rows[1]["cities"]["Lagos"]
    assert [x["date"] for x in grid.series(rows, ["Lagos"], ["Accra"], [])] == ["2024-01-01"]
