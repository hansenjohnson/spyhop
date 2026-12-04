"""Values chosen for a sighting combined from resights (Tools → Resights → Combined values), kept per survey in
<survey>_consolidated.csv (SightNo, column, value, time) rather than as edits to the sightings. The export uses
them instead of the consolidation rules' choice (§8 of the spec)."""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime
from pathlib import Path

HEADER = ["SightNo", "column", "value", "time"]


def path(folder: Path, prefix: str) -> Path:
    return Path(folder) / f"{prefix}_consolidated.csv"


def load(folder: Path, prefix: str) -> dict[str, dict[str, str]]:
    """SightNo → {column key: value}."""
    p = path(folder, prefix)
    out: dict[str, dict[str, str]] = {}
    if not p.is_file():
        return out
    with open(p, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            sn, col = (r.get("SightNo") or "").strip(), (r.get("column") or "").strip()
            if sn and col:
                out.setdefault(sn, {})[col] = r.get("value") or ""
    return out


def save(folder: Path, prefix: str, sightno: str, column: str, value: str | None) -> dict[str, dict[str, str]]:
    """Set (value) or clear (None) one choice; returns them all."""
    sightno, column = str(sightno).strip(), str(column).strip()
    if not sightno or not column:
        raise ValueError("Which sighting and column?")
    p = path(folder, prefix)
    rows = []
    if p.is_file():
        with open(p, newline="", encoding="utf-8-sig") as fh:
            rows = [r for r in csv.DictReader(fh) if not ((r.get("SightNo") or "").strip() == sightno and (r.get("column") or "").strip() == column)]
    if value is not None:
        rows.append({"SightNo": sightno, "column": column, "value": str(value).strip(),
                     "time": datetime.now().astimezone().isoformat(timespec="seconds")})
    if rows:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=HEADER, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        tmp = p.with_suffix(".csv.tmp")
        tmp.write_text(buf.getvalue(), encoding="utf-8")
        os.replace(tmp, p)
    elif p.is_file():
        p.unlink()
    return load(folder, prefix)
