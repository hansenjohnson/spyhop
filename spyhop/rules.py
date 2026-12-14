"""Rules (0.52): a team's own checks of the values in one row of Sightings, Effort, Events or (0.71) one of the
template's own tables.

Each rule: "if <conditions> then <conditions>". The rule applies to a row when every "if" condition holds
(no "if" conditions: every row); then every "then" condition must hold, or the row breaks the rule.
Rules are part of the template's data part (rules.csv in templates/current), so they can't change during
a survey, and the Error check runs them (check "Rules").

rules.csv columns: on (yes/no), table, level (error/warning/info), if, then, message, resights
(include/skip, Sightings only). "if" and "then" are conditions joined by " AND ", each written
"<column> <test> <value>", e.g.  Behaviors includes Mom/calf AND Species is not Unid. whale
A value in [brackets] is another column of the same row, e.g.  Count >= [Calves]
"is one of" takes values separated by " | ".

0.71: a rule can also count the rows of another table that link to the row: the column "@<table>" (e.g.
@photos) is the number of that table's rows linking to it, e.g. if Images is not None then @photos >= 1.
For Sightings a link to a resight counts for its first sighting, and (links to resights off) a resight counts the
links to its first sighting.

0.84: Sightings also have "@effort", the Effort value in force at the sighting's time (the last Effort row at or
before it), e.g. if @effort is TRANSECT then Bearing is not blank.

A condition on a blank cell is false, except "is blank" (so a rule doesn't apply to a row whose "if"
cell is blank, and a "then" test fails on a blank cell). Number tests are false unless both sides are
numbers (so NA doesn't count as a number).
"""

from __future__ import annotations

import re

from . import schema

TABLES = ("sightings", "effort", "events")          # the built-in ones; tables() adds the template's own (0.71)


def tables() -> list[str]:
    return [*TABLES, *schema.CUSTOM]
LEVELS = ("error", "warning", "info")
COLUMNS = ["on", "table", "level", "if", "then", "message", "resights"]

# test → (label in Spyhop, needs a value, kinds of column it's for)
TESTS = {
    "is": ("is", True, {"text", "choice", "number"}),
    "is not": ("is not", True, {"text", "choice", "number"}),
    "is one of": ("is one of", True, {"text", "choice"}),
    "is not one of": ("is not one of", True, {"text", "choice"}),
    "contains": ("contains", True, {"text", "choice"}),
    "does not contain": ("doesn’t contain", True, {"text", "choice"}),
    "includes": ("includes", True, {"multi"}),
    "does not include": ("doesn’t include", True, {"multi"}),
    "=": ("=", True, {"number", "count"}),
    "!=": ("≠", True, {"number", "count"}),
    ">": (">", True, {"number", "count"}),
    ">=": ("≥", True, {"number", "count"}),
    "<": ("<", True, {"number", "count"}),
    "<=": ("≤", True, {"number", "count"}),
    "is blank": ("is blank", False, {"text", "choice", "multi", "number"}),
    "is not blank": ("isn’t blank", False, {"text", "choice", "multi", "number"}),
}
# longest first, so "is not one of" isn't read as "is not"
_TEST_ORDER = sorted(TESTS, key=len, reverse=True)
_KIND = {"text": "text", "choice": "choice", "multi": "multi", "int": "number", "float": "number", "seq": "number"}

DEFAULT_RULES = (COLUMNS, [
    ["yes", "sightings", "error", "Calves >= 0", "Count >= [Calves]", "More calves than animals: Num should be at least Calves.", "include"],
])


EFFORT_AT = "@effort"           # 0.84: a sighting's effort in force


def kind(col: dict | None) -> str | None:
    """The kind of value a column holds, for rules (None: not usable in a rule, e.g. times and positions)."""
    if not col or (col.get("hidden") and not col.get("rules")) or col["key"] in ("RowID", "Map"):
        return None
    return _KIND.get(col["type"])


def linking(table: str) -> list[str]:
    """0.71: the template's tables with a link column that points at this table. 0.101: and Images (an image shows
    one row of any data table)."""
    out = [k for k in schema.CUSTOM if any(c.get("custom_type") in ("link", "links") and (c.get("target") or "sightings") == table
                                           for c in schema.TABS[k]["columns"])]
    if table in schema.row_tabs() and "images" in schema.TABS:
        out.append("images")
    return out


def columns(table: str) -> list[dict]:
    """The columns a rule on this table can use: [{key, label, kind, list}]. 0.71: and "@<table>", the number of
    rows of a table that link to the row."""
    out = []
    for c in schema.TABS[table]["columns"]:
        if schema.TABS[table].get("derived") and c["key"] in ("EventNo", "Table"):   # 0.68: Events' own bookkeeping
            continue
        k = kind(c)
        if k:
            out.append({"key": c["key"], "label": c["label"], "kind": k, "list": c.get("list")})
    for k in linking(table):
        out.append({"key": f"@{k}", "label": f"{schema.TABS[k]['title']} rows linked to it", "kind": "count", "list": None})
    if table == "sightings" and "effort" in schema.TABS:          # 0.84: the effort in force
        out.append({"key": EFFORT_AT, "label": "Effort in force", "kind": "choice", "list": "effort"})
    return out


def parse_conditions(text: str) -> list[dict]:
    """"Calves >= 0 AND Species is Fin whale" → [{column, test, value}]. Raises ValueError."""
    out = []
    for part in re.split(r"\s+AND\s+", (text or "").strip()):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"(\S+)\s*(.*)$", part)
        col, rest = m.group(1), m.group(2).strip()
        for t in ("<=", ">=", "!=", "=", ">", "<"):          # "Count>=1" written without spaces
            if col.endswith(t) or t in col:
                i = col.find(t)
                col, rest = col[:i], (col[i:] + " " + rest).strip()
                break
        test = next((t for t in _TEST_ORDER if rest == t or rest.startswith(t + " ") or (t in "<=>=!=" and rest.startswith(t))), None)
        if test is None:
            raise ValueError(f"“{part}”: no test after {col} (e.g. is, is not, includes, >=, is blank).")
        value = rest[len(test):].strip()
        out.append({"column": col, "test": test, "value": value})
    return out


def format_conditions(conds: list[dict]) -> str:
    return " AND ".join(" ".join(x for x in (c["column"], c["test"], c.get("value", "")) if x) for c in conds)


def ref(value: str) -> str | None:
    """"[Calves]" → "Calves" (a value taken from another column of the row)."""
    m = re.fullmatch(r"\[\s*([^\]]+?)\s*\]", (value or "").strip())
    return m.group(1) if m else None


def clean_rule(r: dict, i: int, problems: list[str]) -> dict | None:
    """One rule from Template → Rules or rules.csv, checked. Problems go in `problems` ("Rule i: …")."""
    g = lambda k: str((r or {}).get(k, "") or "").strip()      # noqa: E731
    table = g("table").lower()
    if table not in tables():
        problems.append(f"Rule {i}: choose the table (Sightings, Effort, Events or one of the template's tables)"
                        + (f": there's no table “{table}” in this template." if table else "."))
        return None
    level = (g("level").lower() or "error").replace("note", "info")
    if level not in LEVELS:
        problems.append(f"Rule {i}: the level should be error, warning or note.")
        return None
    cols = {c["key"]: c for c in columns(table)}
    sides = {}
    for side in ("if", "then"):
        raw = r.get(side)
        try:
            conds = [dict(c) for c in raw] if isinstance(raw, list) else parse_conditions(str(raw or ""))
        except ValueError as e:
            problems.append(f"Rule {i}: {e}")
            return None
        ok = []
        for c in conds:
            col, test, value = str(c.get("column", "")).strip(), str(c.get("test", "")).strip(), str(c.get("value", "") or "").strip()
            if not col and not test and not value:
                continue
            what = f"Rule {i} ({'if' if side == 'if' else 'then'} {col or '?'})"
            if col not in cols:
                problems.append(f"{what}: {schema.TABS[table]['title']} has no column “{col}” that a rule can use.")
                continue
            if test not in TESTS:
                problems.append(f"{what}: unknown test “{test}”.")
                continue
            label, needs, kinds = TESTS[test]
            k = cols[col]["kind"]
            if k not in kinds:
                problems.append(f"{what}: “{label}” doesn't work with {cols[col]['label']}.")
                continue
            if not needs:
                value = ""
            elif not value:
                problems.append(f"{what}: give a value after “{label}”.")
                continue
            rc = ref(value)
            if rc is not None:
                if rc not in cols:
                    problems.append(f"{what}: [{rc}] isn't a column of {schema.TABS[table]['title']}.")
                    continue
                value = f"[{rc}]"
            elif k in ("number", "count") and test in ("=", "!=", ">", ">=", "<", "<="):
                try:
                    float(value)
                except ValueError:
                    problems.append(f"{what}: “{value}” isn't a number (or a [column]).")
                    continue
            ok.append({"column": col, "test": test, "value": value})
        sides[side] = ok
    if not sides["then"]:
        problems.append(f"Rule {i}: give at least one “then” condition (what must be true).")
        return None
    on = g("on").lower() not in ("no", "off", "false", "0")
    res = "skip" if g("resights").lower() == "skip" and table == "sightings" else "include"
    if not any(c["column"] for c in sides["then"]):
        problems.append(f"Rule {i}: give at least one “then” condition (what must be true).")
        return None
    return {"on": on, "table": table, "level": level, "if": sides["if"], "then": sides["then"],
            "message": g("message"), "resights": res}


def to_csv_row(r: dict) -> list[str]:
    return ["yes" if r["on"] else "no", r["table"], r["level"], format_conditions(r["if"]),
            format_conditions(r["then"]), r["message"], r["resights"]]


def load(rows: list[dict]) -> tuple[list[dict], list[str]]:
    """Rules read from rules.csv: the ones that can be used, and the problems with the others."""
    out, problems = [], []
    for i, r in enumerate(rows, 1):
        c = clean_rule(r, i, problems)
        if c:
            out.append(c)
    return out, problems


# ---- evaluation -------------------------------------------------------------------------------
def _num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _multi(v: str) -> list[str]:
    return [p.strip().lower() for p in (v or "").split(";") if p.strip()]       # 0.87: only ; separates


def holds(c: dict, row: dict, kinds: dict[str, str]) -> bool:
    """Does condition c hold for this row? (kinds: column → kind)"""
    v = str(row.get(c["column"], "") or "").strip()
    t = c["test"]
    if t == "is blank":
        return not v
    if t == "is not blank":
        return bool(v)
    if not v:
        return False
    rc = ref(c["value"])
    other = str(row.get(rc, "") or "").strip() if rc else c["value"]
    if rc and not other:
        return False
    k = kinds.get(c["column"])
    if t in ("=", "!=", ">", ">=", "<", "<="):
        a, b = _num(v), _num(other)
        if a is None or b is None:
            return False
        return {"=": a == b, "!=": a != b, ">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[t]
    if t in ("includes", "does not include"):
        have = _multi(v)
        want = _multi(other) if rc else [other.lower()]
        inc = all(w in have for w in want)
        return inc if t == "includes" else not inc
    vl, ol = v.lower(), other.lower()
    if t == "is":
        return vl == ol if k != "number" or _num(v) is None or _num(other) is None else _num(v) == _num(other)
    if t == "is not":
        return not holds({**c, "test": "is"}, row, kinds)
    opts = [o.strip().lower() for o in other.split("|") if o.strip()]
    if t == "is one of":
        return vl in opts
    if t == "is not one of":
        return vl not in opts
    if t == "contains":
        return ol in vl
    if t == "does not contain":
        return ol not in vl
    return False


def describe(c: dict) -> str:
    label = TESTS.get(c["test"], (c["test"],))[0]
    return " ".join(x for x in (c["column"], label, c.get("value", "")) if x)


def auto_message(rule: dict) -> str:
    then = " and ".join(describe(c) for c in rule["then"])
    cond = " and ".join(describe(c) for c in rule["if"])
    return f"When {cond}, {then} is expected." if cond else f"{then} is expected."


class LinkCounter:
    """0.71: how many rows of each table link to a row (for "@<table>" in a rule). tables: {key: rows}."""

    def __init__(self, tables: dict, link_resights: bool = False):
        self.idx: dict = {}                      # (from table, to table) -> number -> {RowIDs of the linking rows}
        for k in schema.CUSTOM:
            for c in schema.TABS[k]["columns"]:
                if c.get("custom_type") not in ("link", "links"):
                    continue
                to = c.get("target") or "sightings"
                d = self.idx.setdefault((k, to), {})
                for r in tables.get(k) or []:
                    for n in re.split(r"[;,\s]+", str(r.get(c["key"]) or "")):
                        if n:
                            d.setdefault(n, set()).add(r.get("RowID") or id(r))
        S = tables.get("sightings") or []
        self.first = {str(r.get("SightNo")): str(r.get("ResightOf") or "").strip() for r in S}
        self.resights: dict = {}
        for n, o in self.first.items():
            if o:
                self.resights.setdefault(o, []).append(n)
        self.link_resights = link_resights
        # 0.101: the images showing each row (their LinkedTab and LinkedRowID)
        self.images: dict = {}
        for r in tables.get("images") or []:
            if r.get("LinkedTab") and r.get("LinkedRowID"):
                k = (r["LinkedTab"], r["LinkedRowID"])
                self.images[k] = self.images.get(k, 0) + 1
        # 0.84: the Effort rows in time order, for a sighting's effort in force
        from .recorder import parse_time
        eff = []
        for r in tables.get("effort") or []:
            t = parse_time(r.get("DateTime") or "") if r.get("DateTime") else None
            if t is not None:
                eff.append((t.timestamp(), str(r.get("Effort") or "")))
        eff.sort(key=lambda x: x[0])
        self.eff_t, self.eff_v = [x[0] for x in eff], [x[1] for x in eff]
        self._parse = parse_time

    def effort_at(self, row: dict) -> str:
        """The Effort value of the last Effort row at or before the row's time ('' before the first, or no time)."""
        import bisect
        t = self._parse(row.get("DateTime") or "") if row.get("DateTime") else None
        if t is None:
            return ""
        i = bisect.bisect_right(self.eff_t, t.timestamp()) - 1
        return self.eff_v[i] if i >= 0 else ""

    def count(self, table: str, row: dict, frm: str) -> int:
        if frm == "images":                                          # 0.101
            return self.images.get((table, row.get("RowID")), 0)
        key = "SightNo" if table == "sightings" else schema.TABS[table].get("seq")
        n = str(row.get(key) or "").strip()
        if not n:
            return 0
        nums = {n}
        if table == "sightings":
            nums |= set(self.resights.get(n, []))                    # links to its resights count for it
            if self.first.get(n) and not self.link_resights:         # a resight: its first sighting's links
                nums.add(self.first[n])
        d = self.idx.get((frm, table), {})
        return len(set().union(*(d.get(x, set()) for x in nums)))


def with_counts(rule: dict, row: dict, counter: LinkCounter | None) -> dict:
    """The row, with the "@<table>" counts the rule uses."""
    need = {c["column"][1:] for c in rule["if"] + rule["then"] if c["column"].startswith("@")}
    if not need:
        return row
    out = {**row, **{f"@{k}": str(counter.count(rule["table"], row, k) if counter else 0) for k in need if f"@{k}" != EFFORT_AT}}
    if EFFORT_AT[1:] in need and rule["table"] == "sightings":
        out[EFFORT_AT] = counter.effort_at(row) if counter else ""
    return out


def broken(rule: dict, rows: list[dict], is_resight=None, counter: LinkCounter | None = None) -> list[tuple[dict, str]]:
    """The rows that break a rule: [(row, the first "then" column that failed)]. 0.71: counter for @<table>."""
    kinds = {c["key"]: c["kind"] for c in columns(rule["table"])}
    out = []
    for r0 in rows:
        r = with_counts(rule, r0, counter)
        if rule["table"] == "sightings" and rule.get("resights") == "skip" and is_resight and is_resight(r):
            continue
        if not all(holds(c, r, kinds) for c in rule["if"]):
            continue
        bad = next((c for c in rule["then"] if not holds(c, r, kinds)), None)
        if bad:
            # a count isn't a cell: the issue points at the row's number (Sightings: SigNo)
            col = bad["column"] if not bad["column"].startswith("@") else ("SightNo" if rule["table"] == "sightings" else schema.TABS[rule["table"]].get("seq") or "")
            out.append((r0, col))
    return out


def unknown_values(rule: dict, list_values) -> list[str]:
    """Values a rule names that aren't in their column's list (e.g. a species renamed since)."""
    cols = {c["key"]: c for c in columns(rule["table"])}
    out = []
    for c in rule["if"] + rule["then"]:
        col = cols.get(c["column"])
        if not col or not col.get("list") or ref(c["value"]) or c["test"] in ("contains", "does not contain", "is blank", "is not blank"):
            continue
        opts = {o.lower() for o in (list_values(col["list"]) or [])}
        if not opts:
            continue
        vals = c["value"].split("|") if c["test"] in ("is one of", "is not one of") else re.split(r"[;|]", c["value"]) if col["kind"] == "multi" else [c["value"]]
        out += [f"{col['label']} “{v.strip()}”" for v in vals if v.strip() and v.strip().lower() not in opts]
    return out


def schema_info() -> dict:
    """For the Rules tab: the tests and the columns of each table."""
    return {"tests": {k: {"label": v[0], "value": v[1], "kinds": sorted(v[2])} for k, v in TESTS.items()},
            "test_order": list(TESTS), "columns": {t: columns(t) for t in tables()}, "levels": list(LEVELS),
            "tables": [[t, schema.TABS[t]["title"]] for t in tables()]}
