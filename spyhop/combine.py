"""0.89: combining a sighting and its resights into one record (one row per group of animals).

The rules are the template's (setting `resight_combine`, Template → Resights → Combining resights), the same for every
sighting: no value is chosen sighting by sighting. Used by the NARWC export (each group is one record) and by Export
Data → Merged CSV file, resights combined.

Each rule picks one row of the group for a set of columns, or (Behaviors) combines them:
  species    Species and IDrel
  count      Num and Prec
  calves     Calves
  behaviors  Behaviors
  photos     Photos
  position   Time and position: Time, the platform position and heading, Bearing, Ref, Dist, Unit, Alt, SigLat, SigLon
Every other column is the first sighting's (blank: the first resight's that has one); SightNo is the first sighting's,
ResightOf is blank, and Notes are the first sighting's followed by "[Combined with N resights.]" and theirs.
"Highest" and "most precise" go by the order of the column's drop-down list (Template → Dropdowns): the first entry of
ID reliability (Definite) is the most reliable, the first of Count precision (Exact) the most precise, and the last of
Photos (Photos and video) the highest.
"""
from __future__ import annotations

from datetime import datetime, timezone

RULES = {
    "species": ("Species and IDrel", ["Species", "IDrel"], {
        "idrel": "the most reliable ID (IDrel first in its list; the latest on a tie)",
        "first": "the first sighting's", "latest": "the latest row's"}),
    "count": ("Num and Prec", ["Count", "NumConf"], {
        "precise": "the most precise count (Prec first in its list; the largest count on a tie)",
        "largest": "the largest count, with its Prec", "first": "the first sighting's", "latest": "the latest row's"}),
    "calves": ("Calves", ["Calves"], {
        "largest": "the most calves", "count": "with Num", "first": "the first sighting's"}),
    "behaviors": ("Behaviors", ["Behaviors"], {
        "all": "all of them, in order of first appearance", "first": "the first sighting's"}),
    "photos": ("Photos", ["Images"], {
        "highest": "the highest (last in its list)", "first": "the first sighting's"}),
    "position": ("Time and position", ["DateTime", "PlatformLat", "PlatformLon", "VesHdg", "Bearing", "BrgRef", "Distance", "DistUnit",
                                       "Altitude", "SigLat", "SigLon"], {
        "count": "with Num", "species": "with Species", "first": "the first sighting's", "latest": "the latest row's"}),
}
DEFAULT = {"species": "idrel", "count": "precise", "calves": "largest", "behaviors": "all", "photos": "highest",
           "position": "count"}


def clean(d) -> dict:
    """The rules, checked (an unknown rule or choice → ValueError); missing ones take the default."""
    if d is None:
        return dict(DEFAULT)
    if not isinstance(d, dict):
        raise ValueError("The resight combining rules should be an object.")
    out = dict(DEFAULT)
    for k, v in d.items():
        if k not in RULES:
            raise ValueError(f"There's no combining rule “{k}”.")
        if v not in RULES[k][2]:
            raise ValueError(f"{RULES[k][0]}: choose one of {', '.join(RULES[k][2])}.")
        out[k] = v
    return out


def _num(v):
    try:
        return float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def _t(r):
    s = (r.get("DateTime") or "").strip()
    try:
        t = datetime.fromisoformat(s)
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def combine(group: list[dict], rules: dict | None = None, lists: dict | None = None,
            list_of: dict | None = None) -> tuple[dict, dict]:
    """(the combined row, how: {what: (value, from SightNo, why)}) for a first sighting and its resights (group[0] is
    the first sighting). lists: list name → rows (for the orders); list_of: column key → its list name."""
    rules = clean(rules)
    lists, list_of = lists or {}, list_of or {}
    first = group[0]
    out = dict(first)
    how: dict = {}
    if len(group) < 2:
        return out, how
    # the first given value of every column (blank on the first sighting: the first resight that has one)
    for k in out:
        if not str(out.get(k) or "").strip():
            v = next((r.get(k) for r in group[1:] if str(r.get(k) or "").strip()), "")
            if v:
                out[k] = v
    n = len(group)
    order = sorted(range(n), key=lambda i: (_t(group[i]), i))           # in time order
    latest = order[-1]

    def rank(key, r, missing):
        """A row's value's place in its column's list (missing: not in the list or blank)."""
        names = [x.get("name", "") for x in lists.get(list_of.get(key, ""), [])]
        v = (r.get(key) or "").strip()
        return names.index(v) if v in names else missing

    def take(rule, i, why):
        label, cols, _ = RULES[rule]
        for k in cols:
            if k in first:
                out[k] = group[i].get(k, "")
        shown = ["DateTime"] if rule == "position" else [k for k in cols if k in first]
        how[label] = (" / ".join(str(group[i].get(k, "")) for k in shown if str(group[i].get(k, "")).strip()),
                      str(group[i].get("SightNo", "")), why)
        return i

    pick = {}
    r = rules["species"]
    if r == "idrel":
        pick["species"] = min(range(n), key=lambda i: (rank("IDrel", group[i], 10 ** 6), -order.index(i)))
    else:
        pick["species"] = 0 if r == "first" else latest
    take("species", pick["species"], RULES["species"][2][r])

    r = rules["count"]
    counted = [i for i in range(n) if _num(group[i].get("Count")) is not None] or list(range(n))
    if r == "precise":
        pick["count"] = min(counted, key=lambda i: (rank("NumConf", group[i], 10 ** 6), -(_num(group[i].get("Count")) or 0), -order.index(i)))
    elif r == "largest":
        pick["count"] = max(counted, key=lambda i: (_num(group[i].get("Count")) or 0, order.index(i)))
    else:
        pick["count"] = 0 if r == "first" else latest
    take("count", pick["count"], RULES["count"][2][r])

    if "Calves" in first:
        r = rules["calves"]
        if r == "largest":
            i = max(range(n), key=lambda i: (_num(group[i].get("Calves")) if _num(group[i].get("Calves")) is not None else -1, -i))
        else:
            i = pick["count"] if r == "count" else 0
        take("calves", i, RULES["calves"][2][r])

    if "Behaviors" in first:
        if rules["behaviors"] == "all":
            beh = []
            for i in order:
                for b in str(group[i].get("Behaviors") or "").split(";"):
                    if b.strip() and b.strip() not in beh:
                        beh.append(b.strip())
            out["Behaviors"] = "; ".join(beh)
            how["Behaviors"] = (out["Behaviors"], "all", RULES["behaviors"][2]["all"])
        else:
            take("behaviors", 0, RULES["behaviors"][2]["first"])

    if "Images" in first:
        r = rules["photos"]
        i = max(range(n), key=lambda i: (rank("Images", group[i], -1), -i)) if r == "highest" else 0
        take("photos", i, RULES["photos"][2][r])

    r = rules["position"]
    i = {"count": pick["count"], "species": pick["species"], "first": 0, "latest": latest}[r]
    take("position", i, RULES["position"][2][r])

    out["SightNo"], out["ResightOf"] = first.get("SightNo", ""), ""
    rest = [g for g in group[1:]]
    note = (first.get("Notes") or "").strip()
    add = f"[Combined with {len(rest)} resight{'s' if len(rest) != 1 else ''}.]"
    rn = [g.get("Notes", "").strip() for g in rest if (g.get("Notes") or "").strip()]
    if rn:
        add += " Resight notes: " + "; ".join(rn)
    out["Notes"] = f"{note} {add}".strip()
    return out, how


def info() -> dict:
    """For the browser: each rule's label, the columns it sets, and its choices."""
    return {k: {"label": lab, "columns": cols, "choices": ch, "default": DEFAULT[k]} for k, (lab, cols, ch) in RULES.items()}
