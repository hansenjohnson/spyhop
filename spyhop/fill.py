"""Columns filled from instruments (0.79): a decimal-number column of any table can take its value from an
instrument reading Spyhop decodes from the NMEA inputs (`fill: {"instrument": <key>}` in tables.json, with the
column's `unit`). Filled when a row is added: from the latest reading if it's at most MAX_AGE_S old, or, for a row
added for a past time, from the survey's instrument record (<survey>_nmea.csv, kept every 5 s while a survey is
active) within MAX_AGE_S of the row's time. Typed values are never overwritten. The Voice column marks which cells
were filled (i=…) and which had no recent reading (n=…), so the grid can show them.
"""
from __future__ import annotations

MAX_AGE_S = 60

# key → (label, the reading's own unit, the units a column may use)
SOURCES = {
    "wind_true_speed": ("True wind speed", "kn", ("kn", "m/s", "km/h")),
    "wind_true_dir": ("True wind direction", "°", ("°",)),
    "wind_app_speed": ("Apparent wind speed", "kn", ("kn", "m/s", "km/h")),
    "wind_app_angle": ("Apparent wind angle", "°", ("°",)),
    "water_temp": ("Water temperature (SST)", "°C", ("°C", "°F")),
    "air_temp": ("Air temperature", "°C", ("°C", "°F")),
    "humidity": ("Relative humidity", "%", ("%",)),
    "pressure": ("Barometric pressure", "hPa", ("hPa", "inHg")),
    "depth": ("Depth", "m", ("m", "ft")),
    "stw": ("Speed through water", "kn", ("kn", "m/s", "km/h")),
    "gps_alt": ("GPS altitude (above mean sea level)", "m", ("m", "ft")),     # 0.82: GGA
}
DECIMALS = {"°": 0, "%": 0, "kn": 1, "m/s": 1, "km/h": 1, "°C": 1, "°F": 1, "hPa": 1, "inHg": 2, "m": 1, "ft": 0}


def units(key: str) -> tuple[str, ...]:
    return SOURCES[key][2] if key in SOURCES else ()


def convert(value: float, key: str, unit: str) -> float:
    """A reading in its own unit → the column's unit."""
    base = SOURCES[key][1]
    v = float(value)
    if unit == base or unit == "":
        return v
    if base == "kn":
        return v * {"m/s": 0.514444, "km/h": 1.852}[unit]
    if base == "°C" and unit == "°F":
        return v * 9 / 5 + 32
    if base == "hPa" and unit == "inHg":
        return v / 33.8639
    if base == "m" and unit == "ft":
        return v / 0.3048
    raise ValueError(f"{unit} isn't a unit for {SOURCES[key][0]}")


def text(value: float, key: str, unit: str) -> str:
    v = convert(value, key, unit)
    if SOURCES[key][1] == "°":
        v = v % 360
    d = 0 if key == "gps_alt" else DECIMALS.get(unit or SOURCES[key][1], 1)
    s = f"{v:.{d}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def clean(fill, unit: str | None) -> tuple[dict | None, str, str | None]:
    """(fill, unit, problem) for a column's fill setting: {"instrument": key} (or "nmea:<key>"), its unit checked
    (blank: the reading's own unit)."""
    if isinstance(fill, str):
        key = fill.split(":", 1)[1] if fill.startswith("nmea:") else fill
    elif isinstance(fill, dict):
        key = str(fill.get("instrument") or "")
    else:
        return None, unit or "", "its fill should name an instrument reading."
    if key not in SOURCES:
        return None, unit or "", f"there's no instrument reading “{key}” (one of {', '.join(SOURCES)})."
    u = (unit or "").strip() or SOURCES[key][1]
    if u not in SOURCES[key][2]:
        return {"instrument": key}, SOURCES[key][1], f"{SOURCES[key][0]} is in {' or '.join(SOURCES[key][2])}, not {u}."
    return {"instrument": key}, u, None


def public() -> dict:
    """For the table editor: key → {label, unit (default), units}."""
    return {k: {"label": lab, "unit": u, "units": list(us)} for k, (lab, u, us) in SOURCES.items()}
